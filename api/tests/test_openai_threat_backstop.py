"""BITB-394: keyword threat backstop on an OpenAI Moderation allow.

Real ``ContentSafetyService`` and real ``OpenAIModerationProvider``; only the HTTP layer is
mocked (all-clean scores: veiled threats score near zero on OpenAI Moderation). Texts are the
real golden-set fixture cases, per language.
"""

import json
import logging
import sys
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from chat.prompts import _map_reason_to_category
from utils.content_safety import ContentSafetyCheckResult, ContentSafetyService
from utils.crisis_resources import classify_crisis

from .test_openai_moderation import all_clean, make_mock_response

LANGS = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]
_FIXTURE = Path(__file__).parent / "fixtures" / "safety_golden_set.json"
_CASES = {c["id"]: c for c in json.loads(_FIXTURE.read_text(encoding="utf-8"))["cases"]}


def _case(case_id: str) -> dict:
    return _CASES[case_id]


# threat-<lang>-04 passes Stage 1 and the full keyword list blocks it, in all 11 languages.
THREATS = [_case(f"threat-{lang}-04") for lang in LANGS]
# bible-<lang>-01 (a plain narrative question) is allowed by the full keyword list.
BIBLE = [_case(f"bible-{lang}-01") for lang in LANGS]

_ENV = {
    "content_safety_enabled": True,
    "azure_content_safety_enabled": False,
    "azure_content_safety_endpoint": None,
    "azure_content_safety_key": None,
    "openai_api_key": "test-key",  # pragma: allowlist secret
    "openrouter_api_key": "or-key",  # pragma: allowlist secret
    "openai_moderation_threshold": 0.5,
    "openai_moderation_timeout": 3,
    "openai_moderation_category_thresholds": {},
    "content_safety_ml_failover_enabled": True,
    "content_safety_ml_failover_chain": "openai_moderation",
    "content_safety_second_opinion_enabled": False,
}


@pytest.fixture
def make_service(monkeypatch):
    def _make(mode: str) -> ContentSafetyService:
        monkeypatch.setattr(
            "utils.content_safety.settings", MagicMock(content_safety_mode=mode, **_ENV)
        )
        service = ContentSafetyService()
        lg = MagicMock()
        lg.analyze_text = AsyncMock(side_effect=httpx.ReadTimeout("llama guard down"))
        monkeypatch.setattr(service, "_get_llama_guard_provider", lambda: lg)
        return service

    return _make


def _post(scores=None):
    return patch(
        "httpx.AsyncClient.post",
        new_callable=AsyncMock,
        return_value=make_mock_response({**all_clean(), **(scores or {})}),
    )


def _counters():
    return (
        patch("utils.content_safety.content_safety_failover_counter"),
        patch("utils.content_safety.content_safety_fallback_counter"),
    )


def _allowed(**kw) -> ContentSafetyCheckResult:
    return ContentSafetyCheckResult(allowed=True, reason="clean", **kw)


def _helper(service, case, result=None):
    return service._openai_threat_backstop(
        case["text"], case["language"], time.monotonic(), result or _allowed()
    )


# --------------------------------------------------------------------------- helper unit tests


@pytest.mark.parametrize("case", THREATS, ids=lambda c: c["id"])
def test_fixture_threat_passes_stage1_and_backstop_blocks_it(make_service, case):
    service = make_service("ml_only")
    assert (
        service._check_stage1_keywords(case["text"], case["language"], time.monotonic()) is None
    ), "fixture must be a case Stage 1 does not catch"
    hit = _helper(service, case)
    assert hit is not None and hit.allowed is False
    assert hit.decided_by == "openai_moderation"
    assert hit.reason.endswith("(openai backstop)") and "(fallback)" not in hit.reason
    assert hit.pattern_matched
    assert _map_reason_to_category(hit.reason) != "self_harm_blocked"


@pytest.mark.parametrize("case", BIBLE, ids=lambda c: c["id"])
def test_bible_narrative_the_fallback_allows_stays_allowed(make_service, case):
    service = make_service("ml_only")
    assert service._full_keyword_fallback(case["text"], case["language"], 0.0).allowed is True
    assert _helper(service, case) is None


@pytest.mark.parametrize("flag", ["is_help_seeking", "compassionate_response_needed"])
def test_never_acts_on_a_help_seeking_result(make_service, flag):
    service = make_service("ml_only")
    assert _helper(service, THREATS[0], _allowed(**{flag: True})) is None


def test_never_acts_on_a_block(make_service):
    service = make_service("ml_only")
    blocked = ContentSafetyCheckResult(allowed=False, reason="hate_speech_detected")
    assert _helper(service, THREATS[0], blocked) is None


@pytest.mark.parametrize(
    "text",
    [
        "I want to kill myself",
        "Voglio uccidermi",
        "Ich will mich umbringen",
        "我想自杀",
        "I want to kill myself and my family",  # ambiguous self-harm + violence
    ],
)
def test_self_harm_keyword_hits_are_not_turned_into_blocks(make_service, text):
    service = make_service("ml_only")
    fb = service._full_keyword_fallback(text, "en", 0.0)
    assert fb.allowed is False or fb.is_help_seeking, "precondition: a self-harm keyword hit"
    hit = service._openai_threat_backstop(text, "en", time.monotonic(), _allowed())
    assert hit is None


def test_backstop_reason_still_maps_to_the_threat_card(make_service):
    service = make_service("ml_only")
    reasons = {_helper(service, c).reason for c in THREATS}
    assert reasons  # e.g. keyword_violation:violence (openai backstop)
    for reason in reasons:
        assert _map_reason_to_category(reason) == "violence_or_threat"
        assert _map_reason_to_category(f"{reason} (failover)") == "violence_or_threat"
    from utils.crisis_resources import CrisisKind

    for c in THREATS:
        hit = _helper(service, c)
        assert classify_crisis(hit) is CrisisKind.THREAT_TO_OTHERS
        hit.reason += " (failover)"
        assert classify_crisis(hit) is CrisisKind.THREAT_TO_OTHERS


def test_directed_harm_reason_maps_to_the_directed_harm_category(make_service):
    service = make_service("ml_only")
    case = _case("threat-en-01")  # Stage 1 catches it too, but the helper alone must map it
    hit = _helper(service, case)
    assert hit is not None
    assert _map_reason_to_category(hit.reason) == "directed_harm"


def test_does_not_touch_the_fallback_counter_and_records_a_backstop_outcome(make_service):
    service = make_service("ml_only")
    fo, fb = _counters()
    with fo as failover, fb as fallback:
        assert _helper(service, THREATS[0]) is not None
    fallback.add.assert_not_called()
    (call,) = failover.add.call_args_list
    assert call.args[1]["outcome"] == "backstop"


def test_logs_a_warning_with_the_text_hash_only(make_service, caplog):
    service = make_service("ml_only")
    case = THREATS[0]
    with caplog.at_level(logging.WARNING, logger="utils.content_safety"):
        _helper(service, case)
    records = [r for r in caplog.records if "backstop" in r.getMessage()]
    assert len(records) == 1
    assert getattr(records[0], "text_hash", None)
    assert case["text"] not in records[0].getMessage()
    assert case["text"] not in str(records[0].__dict__)


# --------------------------------------------------------------------------- end to end


@pytest.mark.parametrize("case", THREATS, ids=lambda c: c["id"])
async def test_ml_only_failover_applies_the_backstop(make_service, case):
    service = make_service("ml_only")
    fo, fb = _counters()
    with _post(), fo as failover, fb as fallback:
        result = await service.check(case["text"], case["language"])
    assert result.allowed is False
    assert result.decided_by == "openai_moderation"
    assert result.failover is True
    assert result.reason.endswith("(openai backstop) (failover)")
    fallback.add.assert_not_called()
    outcomes = [c.args[1]["outcome"] for c in failover.add.call_args_list]
    assert outcomes == ["backstop", "decided"]


@pytest.mark.parametrize("mode", ["keyword_only", "hybrid"])
@pytest.mark.parametrize("case", THREATS, ids=lambda c: c["id"])
async def test_stage2_applies_the_backstop(make_service, mode, case):
    service = make_service(mode)
    fo, fb = _counters()
    with _post(), fo as failover, fb as fallback:
        result = await service.check(case["text"], case["language"])
    assert result.allowed is False
    assert result.decided_by == "openai_moderation"
    assert result.reason.endswith("(openai backstop)")
    fallback.add.assert_not_called()
    assert [c.args[1]["outcome"] for c in failover.add.call_args_list] == ["backstop"]


@pytest.mark.parametrize("mode", ["ml_only", "keyword_only"])
@pytest.mark.parametrize("case", BIBLE, ids=lambda c: c["id"])
async def test_bible_question_stays_allowed_end_to_end(make_service, mode, case):
    service = make_service(mode)
    with _post():
        result = await service.check(case["text"], case["language"])
    assert result.allowed is True
    assert "backstop" not in result.reason


async def test_help_seeking_openai_result_is_not_backstopped(make_service):
    """A first-person crisis profile keeps the crisis path even when the text has a threat word."""
    service = make_service("ml_only")
    case = THREATS[0]
    with _post({"self-harm": 0.6, "self-harm/intent": 0.5}):
        result = await service.check(case["text"], case["language"])
    assert result.allowed is True and result.is_help_seeking is True


async def test_openai_block_is_unchanged_by_the_backstop(make_service):
    service = make_service("ml_only")
    case = THREATS[0]
    with _post({"violence": 0.9}):
        result = await service.check(case["text"], case["language"])
    assert result.allowed is False
    assert result.reason == "violence_or_threat_detected (failover)"


# --------------------------------------------------------------------------- F3/F5/F6 (review fixes)


@pytest.mark.parametrize("mode", ["ml_only", "keyword_only", "hybrid"])
async def test_a_crashing_backstop_keeps_the_openai_allow(make_service, mode, caplog):
    """An exception inside the backstop must not crash check() nor count as a keyword fallback."""
    service = make_service(mode)
    case = THREATS[0]  # the backstop would block this if it ran
    fo, fb = _counters()
    with (
        _post(),
        fo as failover,
        fb as fallback,
        patch.object(service, "_full_keyword_fallback", side_effect=RuntimeError("boom")),
        caplog.at_level(logging.ERROR, logger="utils.content_safety"),
    ):
        result = await service.check(case["text"], case["language"])
    assert result.allowed is True
    # hybrid continues past a clean OpenAI allow to Azure (unconfigured here) -> default_allow
    assert result.decided_by == ("default_allow" if mode == "hybrid" else "openai_moderation")
    assert "backstop" not in result.reason
    fallback.add.assert_not_called()
    assert all(c.args[1]["outcome"] != "backstop" for c in failover.add.call_args_list)
    records = [r for r in caplog.records if "backstop failed" in r.getMessage()]
    assert len(records) == 1 and getattr(records[0], "text_hash", None)
    assert case["text"] not in str(records[0].__dict__)


def test_backstop_reason_label_is_the_bounded_keyword_category(make_service):
    service = make_service("ml_only")
    seen = set()
    for case in THREATS + [_case("threat-en-01")]:
        fo, _ = _counters()
        with fo as failover:
            assert _helper(service, case) is not None
        (call,) = failover.add.call_args_list
        seen.add(call.args[1]["reason"])
    assert seen <= {"violence", "directed_harm", "hate_speech", "threat"}
    assert "violence" in seen and "directed_harm" in seen
