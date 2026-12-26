"""BITB-399: a blocked sample records which safety layer blocked it, why, the S-codes and the
chat message id, per decision path.

Drives the real ``ChatService._check_content_safety`` over a real ``ContentSafetyService`` (mock
providers) with a spy on ``record_blocked_sample`` -- asserting the persisted-field contract
at the writer boundary, plus ``message_id`` threading through ``chat()`` / ``chat_stream()``.
"""

import sys
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from chat.service import ChatRequest, ChatService
from config import settings
from providers.azure_content_safety import ContentSafetyResult
from tests.test_content_safety_decided_by import (
    DEFAULT_UNSAFE,
    NARRATIVE,
    _provider,
    _service,
    _settings,
)
from utils.content_safety import ContentSafetyCheckResult

LANGS = list(NARRATIVE)


def _chat_service() -> ChatService:
    embedding = MagicMock()
    embedding.embed = AsyncMock(return_value=MagicMock(embedding=[0.1] * 1536))
    return ChatService(MagicMock(), MagicMock(), embedding)


async def _run_check(monkeypatch, safety_service, message=DEFAULT_UNSAFE, language="en", **kw):
    """Run _check_content_safety; return (outcome, writer kwargs or None)."""
    monkeypatch.setattr(settings, "content_safety_enabled", True)
    spy = AsyncMock()
    with (
        patch("chat.service.get_content_safety_service", return_value=safety_service),
        patch("feedback.blocked_samples.record_blocked_sample", spy),
    ):
        outcome = await _chat_service()._check_content_safety(message, language, "sess-1", **kw)
    return outcome, (spy.await_args.kwargs if spy.await_args else None)


async def test_stage1_keyword_block_records_provenance(monkeypatch):
    _settings(monkeypatch)
    svc = _service(monkeypatch)
    blocked = ContentSafetyCheckResult(
        allowed=False, reason="violence_or_threat", decided_by="stage1_keywords"
    )
    monkeypatch.setattr(svc, "_check_stage1_keywords", lambda *a: blocked)
    mid = str(uuid.uuid4())
    outcome, kw = await _run_check(monkeypatch, svc, message_id=mid)
    assert not outcome.allowed
    assert kw["decided_by"] == "stage1_keywords"
    assert kw["reason"] == "violence_or_threat"
    assert kw["violated_categories"] == []
    assert kw["message_id"] == mid


@pytest.mark.parametrize("codes", [["S1"], ["S11", "S6"]])
async def test_llama_guard_ml_only_records_s_codes(monkeypatch, codes):
    _settings(monkeypatch)
    lg = _provider(ContentSafetyResult(allowed=False, reason="unsafe", violated_categories=codes))
    outcome, kw = await _run_check(monkeypatch, _service(monkeypatch, lg=lg), message_id="x")
    assert not outcome.allowed
    assert kw["decided_by"] == "llama_guard"
    assert kw["reason"] == "unsafe"
    assert kw["violated_categories"] == codes


async def test_secondary_failover_records_openai_moderation(monkeypatch):
    _settings(monkeypatch)
    lg = _provider(error=httpx.ReadTimeout("down"))
    mod = _provider(ContentSafetyResult(allowed=False, reason="violence"))
    _, kw = await _run_check(monkeypatch, _service(monkeypatch, lg=lg, moderation=mod))
    assert kw["decided_by"] == "openai_moderation"
    assert kw["reason"].endswith("(failover)")


async def test_keyword_fallback_records_layer_but_never_the_matched_pattern(monkeypatch):
    _settings(monkeypatch)
    err = httpx.ReadTimeout("down")
    svc = _service(monkeypatch, lg=_provider(error=err), moderation=_provider(error=err))
    _, kw = await _run_check(monkeypatch, svc)
    assert kw["decided_by"] == "keyword_fallback"
    assert "pattern_matched" not in kw  # privacy: the matched phrase is never persisted
    assert not any("pattern" in k for k in kw)


async def test_finalize_recheck_records_nothing(monkeypatch):
    _settings(monkeypatch)
    lg = _provider(ContentSafetyResult(allowed=False, reason="unsafe"))
    outcome, kw = await _run_check(monkeypatch, _service(monkeypatch, lg=lg), record_sample=False)
    assert not outcome.allowed and kw is None


@pytest.mark.parametrize("lang", LANGS)
async def test_provenance_is_language_independent(monkeypatch, lang):
    _settings(monkeypatch)
    lg = _provider(ContentSafetyResult(allowed=False, reason="unsafe", violated_categories=["S1"]))
    _, kw = await _run_check(
        monkeypatch, _service(monkeypatch, lg=lg), message=NARRATIVE[lang], language=lang
    )
    assert kw["decided_by"] == "llama_guard"
    assert kw["violated_categories"] == ["S1"]
    assert kw["language"] == lang


async def test_input_filter_records_provenance(monkeypatch):
    from fastapi import HTTPException
    from starlette.datastructures import Headers

    from utils import security

    spy = AsyncMock()
    request = MagicMock()
    request.method = "POST"
    request.json = AsyncMock(return_value={"message": "bad words", "session_id": "s1"})
    request.client.host = "127.0.0.1"
    request.headers = Headers({})
    monkeypatch.setattr(settings, "content_filter_enabled", True)
    fake_filter = MagicMock()
    fake_filter.check.return_value = (False, security.ViolationType.PROFANITY, "profanity")
    monkeypatch.setattr(security, "get_content_filter", lambda: fake_filter)
    with patch("feedback.blocked_samples.record_blocked_sample", spy):
        with pytest.raises(HTTPException):
            await security.check_content_filter(request)
    kw = spy.await_args.kwargs
    assert kw["decided_by"] == "input_filter"
    assert kw["reason"] == "profanity"
    assert kw.get("message_id") is None


def _patch_pipeline(stack_target: ChatService, outcome):
    return (
        patch.object(stack_target, "_check_content_safety", AsyncMock(return_value=outcome)),
        patch("chat.service.detect_language", return_value="en"),
        patch("chat.service.resolve_translation", return_value="KJV"),
        patch("chat.service.get_translation_info", return_value=None),
        patch("chat.service.get_model_override_for_language", return_value=None),
    )


def _blocked_outcome():
    from chat.service import _SafetyOutcome

    return _SafetyOutcome(allowed=False, compassionate=False, reason="violence", categories={})


async def test_chat_threads_message_id_to_check_and_response():
    svc = _chat_service()
    p = _patch_pipeline(svc, _blocked_outcome())
    with p[0] as check, p[1], p[2], p[3], p[4]:
        resp = await svc.chat(ChatRequest(message="harm text"))
    sent = check.await_args.kwargs["message_id"]
    uuid.UUID(sent)
    assert resp.message_id == sent


async def test_chat_stream_threads_message_id_to_check_and_metadata():
    svc = _chat_service()
    p = _patch_pipeline(svc, _blocked_outcome())
    with p[0] as check, p[1], p[2], p[3], p[4]:
        chunks = [c async for c in svc.chat_stream(ChatRequest(message="harm text"))]
    sent = check.await_args.kwargs["message_id"]
    meta = next(c for c in chunks if c["type"] == "metadata")
    assert meta["message_id"] == sent
