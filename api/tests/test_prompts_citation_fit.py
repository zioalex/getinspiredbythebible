"""BITB-404: cited verses must support the point they illustrate (prompt-level rule)."""

import pytest

from chat.prompts import (
    COMPASSIONATE_RESPONSE_ADDENDUM,
    COMPASSIONATE_RESPONSE_ADDENDUM_NO_CARD,
    build_search_context_prompt,
    get_compassionate_addendum,
    get_prayer_lookup_prompt,
    get_system_prompt,
)

LANGUAGES = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]
_RESULTS = {"verses": [{"reference": "Psalm 142:6", "text": "Attend unto my cry."}]}


@pytest.mark.parametrize("lang", LANGUAGES)
def test_system_prompt_carries_fit_rule(lang):
    prompt = get_system_prompt(lang)
    assert "Cite only verses that fit" in prompt
    assert "citing fewer verses is fine" in prompt


@pytest.mark.parametrize("lang", LANGUAGES)
def test_prayer_prompt_builds(lang):
    assert get_prayer_lookup_prompt(lang)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_search_context_has_fit_rule_regardless_of_language(lang):
    # The search context is language-agnostic English; the user language only affects the reply.
    out = build_search_context_prompt(_RESULTS)
    assert "plain meaning directly supports the sentence" in out
    assert "Skip any verse above that does not fit" in out
    assert "never stretch a verse out of its context" in out
    assert lang  # parametrized for parity with the 11-language rule


@pytest.mark.parametrize("supports_card", [True, False])
def test_addendum_fixed_verses_are_fallback_only(supports_card):
    addendum = get_compassionate_addendum(supports_card)
    assert addendum in (COMPASSIONATE_RESPONSE_ADDENDUM, COMPASSIONATE_RESPONSE_ADDENDUM_NO_CARD)
    assert "Only if none fit" in addendum
    assert "plain meaning matches their situation" in addendum
    for ref in ("Psalm 34:18", "Psalm 46:1", "Matthew 11:28", "Isaiah 41:10"):
        assert ref in addendum  # crisis fallback verses are kept
