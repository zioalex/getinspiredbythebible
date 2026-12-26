"""BITB-314: monitor-probe traffic is labelled synthetic="true" on content-safety counters.

The keyword-fallback SLO (BITB-290) drops those rows, so real traffic must carry exactly the
attributes it had before, and probe traffic on every route that runs the check must be labelled.
"""

import ast
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent))

import utils.content_safety as content_safety_module
import utils.monitor_probe as monitor_probe
import utils.safety_second_opinion as second_opinion_module
from config import settings
from main import app
from providers.base import LLMResponse
from providers.factory import get_embedding_provider, get_llm_provider
from scripture.database import get_db_session
from tests.test_content_safety_decided_by import LANGS, NARRATIVE, _service, _settings
from utils.monitor_probe import PROBE_HEADER, mark_synthetic_probe
from utils.security import check_content_filter, require_rate_limit
from utils.turnstile import require_turnstile

SECRET = "probe-secret-value"  # pragma: allowlist secret
SMOKE_SECRET = "smoke-secret-value"  # pragma: allowlist secret
PROBE_URL = "/health/content-safety-probe"
PATHS = [PROBE_URL, "/api/v1/chat/stream", "/api/v1/chat"]


@pytest.fixture
def counters(monkeypatch):
    mocks = {}
    for name in ("checks", "fallback"):
        mocks[name] = MagicMock()
        monkeypatch.setattr(content_safety_module, f"content_safety_{name}_counter", mocks[name])
    return mocks


def _attributes(counter) -> list[dict]:
    return [c.args[1] for c in counter.add.call_args_list]


# ---------------------------------------------------------------------------
# Service level
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("synthetic", [True, False])
@pytest.mark.parametrize("lang", LANGS)
async def test_service_counters_labelled_only_for_probes(monkeypatch, counters, lang, synthetic):
    # ml_only, no Llama Guard, no failover: one check and one keyword fallback.
    _settings(monkeypatch, content_safety_ml_failover_enabled=False)
    token = monitor_probe._synthetic_request.set(synthetic)
    try:
        await _service(monkeypatch).check(NARRATIVE[lang], lang)
    finally:
        monitor_probe._synthetic_request.reset(token)

    extra = {"synthetic": "true"} if synthetic else {}
    assert _attributes(counters["checks"]) == [{"mode": "ml_only", **extra}]
    assert _attributes(counters["fallback"]) == [
        {
            "stage": "llama_guard",
            "reason": "provider_unavailable",
            "failure_class": "other",
            "failover": "disabled",
            **extra,
        }
    ]


async def test_dependency_resets_flag_for_a_normal_request(monkeypatch):
    monkeypatch.setattr(monitor_probe.settings, "monitor_probe_secret", SECRET)
    probe, normal = MagicMock(headers={PROBE_HEADER: SECRET}), MagicMock(headers={})
    await mark_synthetic_probe(probe)
    assert monitor_probe.is_synthetic_request() is True
    await mark_synthetic_probe(normal)
    assert monitor_probe.is_synthetic_request() is False


def test_every_counter_increment_goes_through_the_helper():
    tree = ast.parse(Path(content_safety_module.__file__).read_text())
    inside_helper = {
        id(node)
        for fn in ast.walk(tree)
        if isinstance(fn, ast.FunctionDef) and fn.name == "_count"
        for node in ast.walk(fn)
    }
    direct = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "add"
        and "counter" in ast.unparse(node.func.value)
        and id(node) not in inside_helper
    ]
    assert direct == [], f"use _count() instead of .add() at lines {direct}"


# ---------------------------------------------------------------------------
# HTTP level, through the real app and the real ContentSafetyService
# ---------------------------------------------------------------------------


class _LLM:
    provider_name = "fake-llm"

    async def chat(self, messages, *args, **kwargs) -> LLMResponse:
        return LLMResponse(content="Grace and peace.", provider="fake-llm", model="fake-model")

    async def chat_stream(self, messages, *args, **kwargs):
        yield "Grace and peace."


async def _noop() -> None:
    return None


async def _fake_db():
    yield object()


@pytest.fixture
def client(monkeypatch):
    # keyword_only without an OpenAI key: check() counts itself and one keyword fallback.
    monkeypatch.setattr(settings, "content_safety_enabled", True)
    monkeypatch.setattr(settings, "content_safety_mode", "keyword_only")
    monkeypatch.setattr(settings, "openai_api_key", None)
    monkeypatch.setattr(settings, "openrouter_api_key", None)
    monkeypatch.setattr(settings, "content_filter_intent_detection", False)
    monkeypatch.setattr(settings, "monitor_probe_secret", SECRET)
    monkeypatch.setattr(settings, "smoke_probe_secret", SMOKE_SECRET)
    monkeypatch.setattr(content_safety_module, "_content_safety_service", None)
    app.dependency_overrides[require_turnstile] = _noop
    app.dependency_overrides[require_rate_limit] = _noop
    app.dependency_overrides[check_content_filter] = _noop
    app.dependency_overrides[get_llm_provider] = lambda: _LLM()
    app.dependency_overrides[get_embedding_provider] = lambda: MagicMock()
    app.dependency_overrides[get_db_session] = _fake_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _send(client, path, secret=None, language="en"):
    body = {"message": NARRATIVE[language], "language": language}
    if path != PROBE_URL:
        body["include_search"] = False
    headers = {PROBE_HEADER: secret} if secret else {}
    response = client.post(path, json=body, headers=headers)
    assert response.status_code == 200, response.text
    if path.endswith("/stream"):
        events = [
            json.loads(line[6:])
            for line in response.text.splitlines()
            if line.startswith("data: {")
        ]
        assert not [e for e in events if "error" in e], events
        assert "data: [DONE]" in response.text


def _labels(counters) -> list[str | None]:
    """The synthetic attribute of every increment since the last call."""
    found = []
    for counter in counters.values():
        assert counter.add.called
        found += [a.get("synthetic") for a in _attributes(counter)]
        counter.reset_mock()
    return found


@pytest.mark.parametrize("secret", [SECRET, SMOKE_SECRET])
@pytest.mark.parametrize("path", PATHS)
def test_valid_secret_labels(client, counters, path, secret):
    _send(client, path, secret)
    assert _labels(counters) == ["true", "true"]


@pytest.mark.parametrize("path", ["/api/v1/chat/stream", "/api/v1/chat"])
@pytest.mark.parametrize("secret", [None, "wrong"])
def test_no_or_wrong_secret_does_not_label(client, counters, path, secret):
    _send(client, path, secret)
    assert _labels(counters) == [None, None]


@pytest.mark.parametrize("secret", [None, "wrong"])
def test_probe_endpoint_without_secret_runs_no_check(client, counters, secret):
    headers = {PROBE_HEADER: secret} if secret else {}
    assert client.post(PROBE_URL, json={"message": "hi"}, headers=headers).status_code == 404
    counters["checks"].add.assert_not_called()


@pytest.mark.parametrize("path", PATHS)
def test_probe_does_not_leak_into_the_next_request(client, counters, path):
    _send(client, path, SECRET)
    assert _labels(counters) == ["true", "true"]
    _send(client, "/api/v1/chat/stream")
    assert _labels(counters) == [None, None]


@pytest.mark.parametrize("lang", LANGS)
def test_stream_probe_labelled_in_every_language(client, counters, lang):
    _send(client, "/api/v1/chat/stream", SECRET, language=lang)
    assert _labels(counters) == ["true", "true"]


@pytest.mark.parametrize("synthetic", [True, False])
async def test_second_opinion_verdict_labelled_only_for_probes(monkeypatch, synthetic):
    """This counter is also incremented outside content_safety.py, so the AST guard misses it."""
    counter = MagicMock()
    monkeypatch.setattr(second_opinion_module, "content_safety_second_opinion_counter", counter)
    llm = MagicMock()
    llm.chat = AsyncMock(return_value=LLMResponse(content="SELF_HARM", model="m", provider="p"))
    token = monitor_probe._synthetic_request.set(synthetic)
    try:
        await second_opinion_module.classify_self_harm_vs_violence("text", "en", llm=llm)
    finally:
        monitor_probe._synthetic_request.reset(token)

    extra = {"synthetic": "true"} if synthetic else {}
    assert _attributes(counter) == [{"verdict": "SELF_HARM", **extra}]
