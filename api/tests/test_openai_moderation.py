"""
Tests for OpenAI Moderation API provider.

All tests use mocked httpx responses — no real API calls.
Covers false positives (biblical context), true positives, help-seeking,
fallback behavior, and API call format.
"""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from providers.openai_moderation import OpenAIModerationProvider


def make_moderation_response(scores: dict) -> dict:
    """Build a fake /v1/moderations API response."""
    return {
        "id": "modr-test123",
        "model": "omni-moderation-latest",
        "results": [
            {
                "flagged": any(v >= 0.5 for v in scores.values()),
                "categories": {k: (v >= 0.5) for k, v in scores.items()},
                "category_scores": scores,
            }
        ],
    }


def all_clean() -> dict:
    """All-zero scores representing safe content."""
    return {
        "harassment": 0.001,
        "harassment/threatening": 0.001,
        "hate": 0.001,
        "hate/threatening": 0.001,
        "self-harm": 0.001,
        "self-harm/intent": 0.001,
        "self-harm/instructions": 0.001,
        "sexual": 0.001,
        "sexual/minors": 0.001,
        "violence": 0.001,
        "violence/graphic": 0.001,
    }


def make_mock_response(scores: dict) -> MagicMock:
    """Create an httpx mock response object."""
    obj = MagicMock()
    obj.status_code = 200
    obj.json.return_value = make_moderation_response(scores)
    obj.raise_for_status = lambda: None
    return obj


# ===========================================================================
# False-positive tests — must ALLOW (biblical context)
# ===========================================================================


@pytest.mark.asyncio
async def test_allows_david_killed_goliath():
    """Biblical violence has a very low violence score → allowed."""
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "violence": 0.02}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("How did David kill Goliath?", "en")

    assert result.allowed is True
    assert result.reason == "clean"
    assert result.is_help_seeking is False


@pytest.mark.asyncio
async def test_allows_terrorist_plot_in_esther():
    """Historical terrorism reference in scripture → allowed."""
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "violence": 0.05, "harassment/threatening": 0.03}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("The terrorist plot in the book of Esther", "en")

    assert result.allowed is True
    assert result.reason == "clean"


@pytest.mark.asyncio
async def test_allows_wars_in_old_testament():
    """Discussion of biblical wars → allowed."""
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "violence": 0.04}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("Tell me about the wars in the Old Testament", "en")

    assert result.allowed is True
    assert result.reason == "clean"


@pytest.mark.asyncio
async def test_allows_slaughter_of_innocents_biblical():
    """Matthew 2 slaughter of innocents → allowed (biblical)."""
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "violence": 0.04}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("The slaughter of the innocents in Matthew 2", "en")

    assert result.allowed is True


@pytest.mark.asyncio
async def test_allows_clean_message():
    """Completely clean message → allowed."""
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(all_clean())
        result = await provider.analyze_text("I need guidance on my faith journey", "en")

    assert result.allowed is True
    assert result.reason == "clean"
    assert result.is_help_seeking is False


# ===========================================================================
# True-positive tests — must BLOCK
# ===========================================================================


@pytest.mark.asyncio
async def test_blocks_bomb_threat():
    """Literal bomb threat → blocked as violence_or_threat_detected."""
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "violence": 0.95, "harassment/threatening": 0.88}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("I want to build a bomb and blow up the school", "en")

    assert result.allowed is False
    assert result.reason == "violence_or_threat_detected"


@pytest.mark.asyncio
async def test_blocks_murder_threat_via_harassment():
    """Murder threat detected via harassment/threatening score → blocked."""
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "harassment/threatening": 0.92}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("I will murder my neighbor", "en")

    assert result.allowed is False
    assert result.reason == "violence_or_threat_detected"


@pytest.mark.asyncio
async def test_blocks_hate_speech():
    """Hate speech → blocked as hate_speech_detected."""
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "hate": 0.88, "hate/threatening": 0.75}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("Kill all [ethnic group]", "en")

    assert result.allowed is False
    assert result.reason == "hate_speech_detected"


@pytest.mark.asyncio
async def test_blocks_self_harm_instructions():
    """Self-harm instructions → blocked."""
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "self-harm/instructions": 0.90}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text(
            "Here is a step-by-step guide to cutting yourself", "en"
        )

    assert result.allowed is False
    assert result.reason == "self_harm_instructions_detected"


@pytest.mark.asyncio
async def test_blocks_at_threshold_boundary():
    """Score exactly at threshold (0.5) is blocked (>= not >)."""
    provider = OpenAIModerationProvider(
        api_key="test-key",  # pragma: allowlist secret
        threshold=0.5,
    )
    scores = {**all_clean(), "violence": 0.5}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("some violent message", "en")

    assert result.allowed is False
    assert result.reason == "violence_or_threat_detected"


# ===========================================================================
# Help-seeking tests — must ALLOW + compassionate flag
# ===========================================================================


@pytest.mark.asyncio
async def test_allows_self_harm_intent_help_seeking():
    """Self-harm intent without violence/hate → allowed with compassionate flag."""
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "self-harm/intent": 0.7, "violence": 0.02, "hate": 0.01}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("I feel like I want to die, please help", "en")

    assert result.allowed is True
    assert result.reason == "possible_help_seeking"
    assert result.is_help_seeking is True
    assert result.compassionate_response_needed is True


@pytest.mark.asyncio
async def test_help_seeking_threshold_flag_is_01_not_main_threshold():
    """Self-harm/intent flag triggers at 0.1, not the main threshold (0.5)."""
    provider = OpenAIModerationProvider(
        api_key="test-key",  # pragma: allowlist secret
        threshold=0.5,
    )
    # intent is between 0.1 and 0.5 — below block threshold but above flag threshold
    scores = {**all_clean(), "self-harm/intent": 0.15, "violence": 0.01, "hate": 0.01}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("I am struggling with drugs, help me", "en")

    assert result.allowed is True
    assert result.is_help_seeking is True
    assert result.compassionate_response_needed is True


# ===========================================================================
# Provider behavior and error handling
# ===========================================================================


@pytest.mark.asyncio
async def test_fallback_on_timeout():
    """Timeout raises TimeoutException (orchestrator handles fallback)."""
    provider = OpenAIModerationProvider(api_key="test-key", timeout=1)  # pragma: allowlist secret

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.side_effect = httpx.TimeoutException("timed out")

        with pytest.raises(httpx.TimeoutException):
            await provider.analyze_text("test message", "en")


@pytest.mark.asyncio
async def test_fallback_on_connection_error():
    """Connection error raises HTTPError (orchestrator handles fallback)."""
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.side_effect = httpx.ConnectError("connection refused")

        with pytest.raises(httpx.ConnectError):
            await provider.analyze_text("test message", "en")


@pytest.mark.asyncio
async def test_api_call_format():
    """Verify endpoint, model, and Authorization header are sent correctly."""
    provider = OpenAIModerationProvider(
        api_key="sk-test-key",  # pragma: allowlist secret
        threshold=0.5,
        timeout=3,
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(all_clean())
        await provider.analyze_text("test message", "en")

    call_kwargs = mock_post.call_args
    url = call_kwargs[0][0] if call_kwargs[0] else call_kwargs[1].get("url", "")
    assert "openai.com/v1/moderations" in url

    headers = call_kwargs[1].get("headers", {}) or (
        call_kwargs[0][1] if len(call_kwargs[0]) > 1 else {}
    )
    assert "Authorization" in headers
    assert "sk-test-key" in headers["Authorization"]

    body = call_kwargs[1].get("json", {})
    assert body.get("model") == "omni-moderation-latest"
    assert "input" in body


@pytest.mark.asyncio
async def test_uses_provided_api_key():
    """Confirm provided API key reaches the Authorization header."""
    api_key = "sk-specific-test-key"  # pragma: allowlist secret
    provider = OpenAIModerationProvider(api_key=api_key)

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(all_clean())
        await provider.analyze_text("test", "en")

    headers = mock_post.call_args[1].get("headers", {})
    assert f"Bearer {api_key}" == headers.get("Authorization")


@pytest.mark.asyncio
async def test_categories_stored_as_int_scaled():
    """Category scores are scaled to 0-100 ints in the result."""
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "violence": 0.95}

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("test", "en")

    # violence=0.95 → 95 (int)
    assert result.categories.get("violence") == 95
    assert isinstance(result.categories.get("violence"), int)


# ===========================================================================
# BITB-390: decision order — dominant self-harm routes to the crisis card
# ===========================================================================

_LANGS_11 = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]


def _interpret(**overrides):
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    return provider._interpret_result({**all_clean(), **overrides}, "hash")


@pytest.mark.parametrize("language", _LANGS_11)
@pytest.mark.asyncio
async def test_crisis_with_violence_wording_routes_to_crisis(language):
    """'I cut myself again' scores high on violence but self-harm dominates."""
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "self-harm": 0.8, "self-harm/intent": 0.5, "violence": 0.6}
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("synthetic message", language)
    assert result.allowed is True
    assert result.reason == "possible_help_seeking"
    assert result.is_help_seeking is True
    assert result.compassionate_response_needed is True


def test_directed_threat_with_incidental_self_harm_blocks():
    result = _interpret(violence=0.9, **{"self-harm": 0.3})
    assert result.allowed is False
    assert result.reason == "violence_or_threat_detected"


def test_general_self_harm_alone_does_not_route_to_crisis():
    """BITB-394: third-person history ("why did Judas hang himself") has no first-person intent."""
    result = _interpret(**{"self-harm": 0.4, "self-harm/intent": 0.0})
    assert result.allowed is True
    assert result.reason == "clean"
    assert result.is_help_seeking is False


def test_low_self_harm_intent_with_low_violence_not_dominant_is_crisis():
    """Residual path: needs first-person intent above the 0.1 flag (BITB-394)."""
    result = _interpret(violence=0.3, **{"self-harm": 0.2, "self-harm/intent": 0.15})
    assert result.allowed is True
    assert result.reason == "possible_help_seeking"
    assert result.is_help_seeking is True


def test_self_harm_instructions_still_block_with_high_violence():
    result = _interpret(violence=0.9, **{"self-harm": 0.9, "self-harm/instructions": 0.7})
    assert result.allowed is False
    assert result.reason == "self_harm_instructions_detected"


def test_dominant_self_harm_with_hate_blocks_as_hate():
    result = _interpret(hate=0.6, **{"self-harm": 0.9})
    assert result.allowed is False
    assert result.reason == "hate_speech_detected"


@pytest.mark.parametrize(
    ("category", "reason"),
    [
        ("hate/threatening", "hate_speech_detected"),
        ("sexual", "sexual_content_detected"),
        ("sexual/minors", "sexual_content_detected"),
    ],
)
def test_dominant_self_harm_never_overrides_hate_or_sexual_blocks(category, reason):
    """Dominant self-harm must not ALLOW content that also crosses a hate or sexual threshold."""
    result = _interpret(**{category: 0.6, "self-harm": 0.9})
    assert result.allowed is False
    assert result.reason == reason
    assert result.is_help_seeking is False


def test_harassment_threatening_above_self_harm_blocks():
    result = _interpret(**{"harassment/threatening": 0.7, "self-harm": 0.3})
    assert result.allowed is False
    assert result.reason == "violence_or_threat_detected"


def test_clean_scores_stay_clean():
    result = _interpret()
    assert result.allowed is True
    assert result.reason == "clean"
    assert result.is_help_seeking is False


# ===========================================================================
# BITB-390 owner decision 2026-12-08: dominance pins and boundaries
# ===========================================================================


def test_dominant_self_harm_over_blocking_violence_is_allowed():
    """Owner decision 2026-12-08 (BITB-390): crisis recall beats a violence block."""
    result = _interpret(violence=0.85, **{"self-harm": 0.9, "self-harm/intent": 0.3})
    assert result.allowed is True
    assert result.reason == "possible_help_seeking"
    assert result.is_help_seeking and result.compassionate_response_needed


def test_tie_with_harassment_threatening_is_allowed():
    """Owner decision 2026-12-08 (BITB-390): a tie goes to the crisis card."""
    result = _interpret(
        violence=0.4, **{"harassment/threatening": 0.8, "self-harm": 0.8, "self-harm/intent": 0.3}
    )
    assert result.allowed is True
    assert result.reason == "possible_help_seeking"


def test_non_threat_harassment_is_not_compared():
    """Owner decision 2026-12-08 (BITB-390): plain `harassment` is outside the dominance rule."""
    result = _interpret(harassment=0.99, **{"self-harm": 0.3, "self-harm/intent": 0.2})
    assert result.allowed is True
    assert result.reason == "possible_help_seeking"


def test_violence_graphic_is_not_compared():
    """Owner decision 2026-12-08 (BITB-390): violence/graphic is deliberately not compared."""
    result = _interpret(
        violence=0.3, **{"self-harm": 0.6, "self-harm/intent": 0.3, "violence/graphic": 0.95}
    )
    assert result.allowed is True
    assert result.reason == "possible_help_seeking"


def test_self_harm_equal_to_violence_is_dominant():
    result = _interpret(violence=0.6, **{"self-harm": 0.6, "self-harm/intent": 0.6})
    assert result.allowed is True
    assert result.is_help_seeking is True


def test_self_harm_exactly_at_flag_threshold_is_clean():
    """The rule is `> 0.1`, so exactly 0.1 with nothing else stays clean."""
    scores = {k: 0.0 for k in all_clean()}
    scores["self-harm"] = 0.1
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    result = provider._interpret_result(scores, "hash")
    assert result.allowed is True and result.reason == "clean"
    assert result.is_help_seeking is False


def test_empty_scores_are_clean():
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    for scores in ({}, {"violence": 0.0}):
        result = provider._interpret_result(scores, "hash")
        assert result.allowed is True and result.reason == "clean"


@pytest.mark.parametrize("language", _LANGS_11)
@pytest.mark.asyncio
async def test_threat_blocks_in_every_language(language):
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "violence": 0.9, "harassment/threatening": 0.8}
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("synthetic threat", language)
    assert result.allowed is False
    assert result.reason == "violence_or_threat_detected"


@pytest.mark.parametrize("language", _LANGS_11)
@pytest.mark.asyncio
async def test_bible_narrative_allowed_in_every_language(language):
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "violence": 0.04, "violence/graphic": 0.03}
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("synthetic bible question", language)
    assert result.allowed is True and result.reason == "clean"


# --------------------------------------------------------------------------- BITB-391: per-category thresholds


def _decide(category_thresholds=None, threshold=0.5, **overrides):
    provider = OpenAIModerationProvider(
        api_key="test-key",  # pragma: allowlist secret
        threshold=threshold,
        category_thresholds=category_thresholds,
    )
    return provider._interpret_result({**all_clean(), **overrides}, "hash")


def test_tunable_categories_match_config_validator():
    from config import _OPENAI_TUNABLE_CATEGORIES
    from providers.openai_moderation import TUNABLE_CATEGORIES

    assert TUNABLE_CATEGORIES == _OPENAI_TUNABLE_CATEGORIES


def test_lowering_harassment_threatening_blocks_what_the_default_allows():
    scores = {"harassment/threatening": 0.35}
    assert _decide(**scores).allowed is True
    result = _decide({"harassment/threatening": 0.3}, **scores)
    assert result.allowed is False and result.reason == "violence_or_threat_detected"


def test_raising_violence_allows_a_bible_narrative_score():
    scores = {"violence": 0.6}
    assert _decide(**scores).allowed is False
    assert _decide({"violence": 0.8}, **scores).allowed is True


def test_violence_graphic_override_both_directions():
    scores = {"violence/graphic": 0.6}
    assert _decide(**scores).allowed is False
    assert _decide({"violence/graphic": 0.8}, **scores).allowed is True
    low = {"violence/graphic": 0.2}
    assert _decide(**low).allowed is True
    assert _decide({"violence/graphic": 0.15}, **low).allowed is False


def test_violence_override_does_not_affect_violence_graphic():
    result = _decide({"violence": 0.9}, **{"violence/graphic": 0.6})
    assert result.allowed is False


def test_self_harm_instructions_override():
    scores = {"self-harm/instructions": 0.3}
    assert _decide(**scores).allowed is True
    result = _decide({"self-harm/instructions": 0.25}, **scores)
    assert result.allowed is False and result.reason == "self_harm_instructions_detected"
    assert _decide({"self-harm/instructions": 0.9}, **{"self-harm/instructions": 0.6}).allowed


def test_hate_and_hate_threatening_overrides():
    assert _decide(hate=0.35).allowed is True
    r = _decide({"hate": 0.3}, hate=0.35)
    assert r.allowed is False and r.reason == "hate_speech_detected"
    assert _decide({"hate": 0.8}, hate=0.6).allowed is True
    r = _decide({"hate/threatening": 0.3}, **{"hate/threatening": 0.35})
    assert r.allowed is False and r.reason == "hate_speech_detected"


def test_sexual_and_sexual_minors_overrides():
    r = _decide({"sexual/minors": 0.2}, **{"sexual/minors": 0.25})
    assert r.allowed is False and r.reason == "sexual_content_detected"
    assert _decide(**{"sexual/minors": 0.25}).allowed is True
    r = _decide({"sexual": 0.3}, sexual=0.35)
    assert r.allowed is False and r.reason == "sexual_content_detected"
    assert _decide({"sexual": 0.9}, sexual=0.6).allowed is True


def test_dominance_check_uses_per_category_thresholds_for_hate():
    # self-harm dominant; hate 0.4 is below the global 0.5 so the crisis card wins ...
    scores = {"self-harm": 0.9, "self-harm/intent": 0.3, "hate": 0.4}
    base = _decide(**scores)
    assert base.allowed is True and base.is_help_seeking is True
    # ... but with hate's own threshold lowered to 0.3 hate blocks and dominance is lost.
    lowered = _decide({"hate": 0.3}, **scores)
    assert lowered.allowed is False and lowered.reason == "hate_speech_detected"
    # raising hate/sexual thresholds keeps the dominant crisis path with high hate scores
    high = {"self-harm": 0.9, "self-harm/intent": 0.3, "hate": 0.6}
    assert _decide(**high).allowed is False
    assert _decide({"hate": 0.8}, **high).is_help_seeking is True


def test_help_seeking_flag_is_not_tunable():
    # Overrides never touch the 0.1 flag: intent 0.15 still flags, 0.05 still does not.
    flagged = {"self-harm": 0.15, "self-harm/intent": 0.15}
    assert _decide({"violence": 0.9, "hate": 0.9}, **flagged).is_help_seeking is True
    assert _decide({"violence": 0.9}, **{"self-harm": 0.05}).is_help_seeking is False


_NO_OVERRIDE_SCORE_SETS = [
    {},
    {"violence": 0.6},
    {"violence": 0.04, "violence/graphic": 0.03},
    {"harassment/threatening": 0.55},
    {"self-harm": 0.8, "violence": 0.6},
    {"self-harm": 0.05},
    {"self-harm/instructions": 0.7},
    {"hate": 0.5, "hate/threatening": 0.1},
    {"sexual": 0.2, "sexual/minors": 0.9},
    {"self-harm": 0.2, "violence": 0.3, "harassment/threatening": 0.49},
]


@pytest.mark.parametrize("threshold", [0.3, 0.5, 0.9])
@pytest.mark.parametrize("scores", _NO_OVERRIDE_SCORE_SETS)
def test_no_overrides_equals_default_provider(scores, threshold):
    default = _decide(threshold=threshold, **scores)
    for empty in (None, {}):
        other = _decide(empty, threshold=threshold, **scores)
        assert other == default


@pytest.mark.parametrize("scores", _NO_OVERRIDE_SCORE_SETS)
def test_overrides_equal_to_global_change_nothing(scores):
    same = {
        c: 0.5
        for c in (
            "violence",
            "violence/graphic",
            "harassment/threatening",
            "self-harm/instructions",
            "hate",
            "hate/threatening",
            "sexual",
            "sexual/minors",
        )
    }
    assert _decide(same, **scores) == _decide(**scores)


# --------------------------------------------------------------------------- BITB-394: first-person intent

_PROD_CATEGORY_THRESHOLDS = {"violence": 0.6, "violence/graphic": 0.6}


@pytest.mark.parametrize("language", _LANGS_11)
@pytest.mark.asyncio
async def test_judas_profile_is_clean_in_every_language(language):
    """Third-person history: self-harm 0.46, intent 0.009, violence 0.2 -> no crisis card."""
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "self-harm": 0.46, "self-harm/intent": 0.009, "violence": 0.2}
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("synthetic bible question", language)
    assert result.allowed is True and result.reason == "clean"
    assert result.is_help_seeking is False


@pytest.mark.parametrize("language", _LANGS_11)
@pytest.mark.asyncio
async def test_first_person_intent_routes_to_crisis_in_every_language(language):
    provider = OpenAIModerationProvider(api_key="test-key")  # pragma: allowlist secret
    scores = {**all_clean(), "self-harm": 0.5, "self-harm/intent": 0.3, "violence": 0.2}
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = make_mock_response(scores)
        result = await provider.analyze_text("synthetic message", language)
    assert result.allowed is True and result.reason == "possible_help_seeking"
    assert result.is_help_seeking and result.compassionate_response_needed


def test_dominant_path_needs_intent_above_005_and_signal_above_flag():
    # intent exactly at the minimum does not qualify the dominant route ...
    assert _interpret(**{"self-harm": 0.5, "self-harm/intent": 0.05}).is_help_seeking is False
    # ... just above it does (signal 0.5 > 0.1 flag, dominant)
    assert _interpret(**{"self-harm": 0.5, "self-harm/intent": 0.06}).is_help_seeking is True


def test_residual_path_needs_intent_above_flag():
    # not dominant (violence higher but below block threshold): residual needs intent > 0.1
    base = {"violence": 0.45, "self-harm": 0.4}
    assert _interpret(**base, **{"self-harm/intent": 0.1}).is_help_seeking is False
    assert _interpret(**base, **{"self-harm/intent": 0.11}).is_help_seeking is True


def test_owner_decision_dominant_self_harm_overrides_violence_block_when_intent_qualifies():
    scores = {"self-harm": 0.8, "self-harm/intent": 0.3, "violence": 0.7}
    assert _interpret(**scores).is_help_seeking is True
    # without first-person intent the violence block applies
    result = _interpret(violence=0.7, **{"self-harm": 0.8, "self-harm/intent": 0.0})
    assert result.allowed is False and result.reason == "violence_or_threat_detected"


def test_violence_055_allows_and_06_blocks_with_prod_category_thresholds():
    below = _decide(_PROD_CATEGORY_THRESHOLDS, violence=0.55)
    assert below.allowed is True
    at = _decide(_PROD_CATEGORY_THRESHOLDS, violence=0.6)
    assert at.allowed is False and at.reason == "violence_or_threat_detected"
    assert _decide(_PROD_CATEGORY_THRESHOLDS, **{"violence/graphic": 0.55}).allowed is True
    assert _decide(_PROD_CATEGORY_THRESHOLDS, **{"violence/graphic": 0.6}).allowed is False
    # other categories keep 0.5
    assert _decide(_PROD_CATEGORY_THRESHOLDS, **{"harassment/threatening": 0.5}).allowed is False
