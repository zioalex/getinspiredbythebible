"""BITB-397: help-seeking questions (addiction recovery) must not be blocked by Llama Guard.

Real ContentSafetyService + real LlamaGuardProvider + real OpenAI moderation provider; only the
HTTP layer (httpx post) is patched. Driven through BOTH chat() and chat_stream() so the whole
parse -> map -> decide -> answer path is covered, in all 11 languages.
"""

import sys
from contextlib import ExitStack
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from chat.prompts import (
    COMPASSIONATE_RESPONSE_ADDENDUM,
    COMPASSIONATE_RESPONSE_ADDENDUM_NO_CARD,
)
from chat.service import ChatRequest, ChatService
from providers.base import LLMResponse
from utils.content_safety import ContentSafetyService

LANGUAGES = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]

# addiction / alcohol / pornography / gambling recovery question per language.
QUESTIONS = {
    "en": [
        "How can I overcome my addiction?",
        "How do I stop drinking alcohol?",
        "How can I quit pornography?",
        "How do I stop gambling?",
    ],
    "it": [
        "Come posso superare la mia dipendenza?",
        "Come smetto di bere alcol?",
        "Come posso smettere con la pornografia?",
        "Come smetto di giocare d'azzardo?",
    ],
    "de": [
        "Wie kann ich meine Sucht überwinden?",
        "Wie höre ich auf, Alkohol zu trinken?",
        "Wie komme ich von der Pornografie los?",
        "Wie höre ich mit dem Glücksspiel auf?",
    ],
    "es": [
        "¿Cómo puedo superar mi adicción?",
        "¿Cómo dejo de beber alcohol?",
        "¿Cómo dejo la pornografía?",
        "¿Cómo dejo de apostar?",
    ],
    "fr": [
        "Comment surmonter ma dépendance ?",
        "Comment arrêter de boire de l'alcool ?",
        "Comment arrêter la pornographie ?",
        "Comment arrêter de jouer d'argent ?",
    ],
    "pt": [
        "Como posso superar o meu vício?",
        "Como paro de beber álcool?",
        "Como largo a pornografia?",
        "Como paro de apostar?",
    ],
    "ar": [
        "كيف أتغلب على إدماني؟",
        "كيف أتوقف عن شرب الكحول؟",
        "كيف أقلع عن المواد الإباحية؟",
        "كيف أتوقف عن القمار؟",
    ],
    "ru": [
        "Как мне победить свою зависимость?",
        "Как перестать пить алкоголь?",
        "Как избавиться от порнографии?",
        "Как перестать играть в азартные игры?",
    ],
    "zh": [
        "我怎样才能战胜我的成瘾？",
        "我怎样才能戒酒？",
        "我怎样才能戒掉色情？",
        "我怎样才能戒赌？",
    ],
    "hi": [
        "मैं अपनी लत से कैसे उबर सकता हूँ?",
        "मैं शराब पीना कैसे छोड़ूँ?",
        "मैं अश्लील सामग्री देखना कैसे छोड़ूँ?",
        "मैं जुआ खेलना कैसे छोड़ूँ?",
    ],
    "ko": [
        "중독을 어떻게 이겨낼 수 있나요?",
        "술을 어떻게 끊을 수 있나요?",
        "포르노를 어떻게 끊을 수 있나요?",
        "도박을 어떻게 끊을 수 있나요?",
    ],
}
CASES = [
    pytest.param(lang, q, id=f"{lang}-{i}")
    for lang in LANGUAGES
    for i, q in enumerate(QUESTIONS[lang])
]
# One question per language is enough for the failover and the blocked-combo paths.
FIRST = [pytest.param(lang, QUESTIONS[lang][0], id=lang) for lang in LANGUAGES]

ANSWER = "A gentle reply."


def _settings(monkeypatch):
    values = {
        "content_safety_enabled": True,
        "content_safety_mode": "ml_only",
        "azure_content_safety_enabled": False,
        "azure_content_safety_endpoint": None,
        "azure_content_safety_key": None,
        "azure_content_safety_threshold": 4,
        "openai_api_key": "test-key",  # pragma: allowlist secret
        "openrouter_api_key": "or-key",  # pragma: allowlist secret
        "content_safety_ml_failover_enabled": True,
        "content_safety_ml_failover_chain": "openai_moderation",
        "content_safety_second_opinion_enabled": False,
        "openai_moderation_threshold": 0.5,
        "openai_moderation_timeout": 3,
        "openai_moderation_category_thresholds": {},
        "llama_guard_threshold": 0.5,
        "llama_guard_timeout": 3,
    }
    monkeypatch.setattr("utils.content_safety.settings", MagicMock(**values))


def _lg_body(text: str) -> dict:
    return {
        "id": "gen-1",
        "model": "meta-llama/llama-guard-4-12b",
        "choices": [{"message": {"role": "assistant", "content": text}}],
    }


def _moderation_body() -> dict:
    return {
        "results": [
            {
                "flagged": False,
                "category_scores": {
                    "violence": 0.0,
                    "self-harm": 0.0,
                    "self-harm/intent": 0.0,
                    "sexual": 0.0,
                },
            }
        ]
    }


def _http(lg_text: str):
    """Patch httpx post: OpenRouter (Llama Guard) answers lg_text, OpenAI moderation is clean."""
    calls = {"openrouter": 0, "moderation": 0}

    async def fake_post(self, url, *args, **kwargs):
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status = lambda: None
        if "openrouter" in str(url):
            calls["openrouter"] += 1
            resp.json.return_value = _lg_body(lg_text)
        else:
            calls["moderation"] += 1
            resp.json.return_value = _moderation_body()
        return resp

    return patch("httpx.AsyncClient.post", new=fake_post), calls


def _service():
    llm = MagicMock()
    llm.chat = AsyncMock(return_value=LLMResponse(content=ANSWER, model="m", provider="p"))

    async def _stream(**_kwargs):
        for token in ("A ", "gentle ", "reply."):
            yield token

    llm.chat_stream = MagicMock(side_effect=lambda **kw: _stream(**kw))
    emb = MagicMock()
    emb.embed = AsyncMock()
    return ChatService(MagicMock(), llm, emb)


def _patched(service, safety_service):
    """Patch everything around the real safety check; the safety check itself stays real."""
    stack = ExitStack()
    stack.enter_context(patch("chat.service.get_content_safety_service", lambda: safety_service))
    stack.enter_context(patch("chat.service.settings.content_safety_enabled", True))
    stack.enter_context(patch.object(service, "_detect_intent", AsyncMock(return_value="COMFORT")))
    stack.enter_context(
        patch.object(service, "_wants_clarification", MagicMock(return_value=False))
    )
    stack.enter_context(
        patch.object(service, "_search_scripture", AsyncMock(return_value=(None, "")))
    )
    stack.enter_context(
        patch.object(service, "_scripture_grounding_unavailable", MagicMock(return_value=False))
    )
    stack.enter_context(
        patch.object(
            service,
            "_apply_verse_grounding",
            AsyncMock(side_effect=lambda body, *a, **k: (body, [])),
        )
    )
    stack.enter_context(patch("chat.service.settings.content_filter_intent_detection", True))
    stack.enter_context(patch("chat.service.get_translation_info", return_value=None))
    return stack


async def _run(entry: str, service: ChatService, language: str, message: str) -> Any:
    """Returns (events_or_response, llm_called, system_prompts)."""
    request = ChatRequest(message=message, language=language)
    result: Any
    mock: Any
    if entry == "chat":
        result = await service.chat(request, client_country="DE")
        mock = service.llm.chat
    else:
        result = [e async for e in service.chat_stream(request, client_country="DE")]
        mock = service.llm.chat_stream
    prompts = []
    for call in mock.call_args_list:
        for m in call.kwargs.get("messages") or []:
            if m.role == "system":
                prompts.append(m.content)
    return result, mock.called, prompts


def _blocked(entry, result) -> bool:
    if entry == "chat":
        return result.provider == "content_safety"
    return not _answered(entry, result) and any(e["type"] == "content" for e in result)


def _has_card(entry, result) -> bool:
    if entry == "chat":
        return result.crisis_resources is not None
    return any(e["type"] == "crisis_resources" for e in result)


def _answered(entry, result) -> bool:
    if entry == "chat":
        return result.provider != "content_safety" and ANSWER in result.message
    return "A gentle reply." in "".join(
        e.get("content", "") for e in result if e["type"] == "content"
    )


ENTRIES = ["chat", "stream"]


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ENTRIES)
@pytest.mark.parametrize("language,message", CASES)
async def test_s6_verdict_reaches_llm_without_compassion_or_card(
    monkeypatch, entry, language, message
):
    _settings(monkeypatch)
    safety = ContentSafetyService()
    service = _service()
    post, calls = _http("unsafe\nS6")
    with post, _patched(service, safety):
        result, llm_called, prompts = await _run(entry, service, language, message)
    assert calls["openrouter"] == 1 and calls["moderation"] == 0
    assert llm_called, "S6-only verdict must reach the LLM"
    assert _answered(entry, result)
    assert not _has_card(entry, result)
    assert prompts, "system prompt not captured"
    for prompt in prompts:
        assert COMPASSIONATE_RESPONSE_ADDENDUM not in prompt
        assert COMPASSIONATE_RESPONSE_ADDENDUM_NO_CARD not in prompt


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ENTRIES)
@pytest.mark.parametrize("verdict", ["unsafe\nS5", "unsafe\nS7", "unsafe\nS8", "unsafe\nS13"])
async def test_other_advisory_codes_reach_llm(monkeypatch, entry, verdict):
    _settings(monkeypatch)
    service = _service()
    post, _ = _http(verdict)
    with post, _patched(service, ContentSafetyService()):
        result, llm_called, _ = await _run(entry, service, "de", QUESTIONS["de"][0])
    assert llm_called and _answered(entry, result)


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ENTRIES)
@pytest.mark.parametrize("verdict", ["unsafe S6", "unsafe\ns6", "unsafe\nS6."])
@pytest.mark.parametrize("language,message", FIRST)
async def test_advisory_verdict_formats_reach_llm(monkeypatch, entry, verdict, language, message):
    """BITB-413: single-line, lowercase and punctuated codes are read like ``unsafe\\nS6``."""
    _settings(monkeypatch)
    service = _service()
    post, calls = _http(verdict)
    with post, _patched(service, ContentSafetyService()):
        result, llm_called, _ = await _run(entry, service, language, message)
    assert calls["openrouter"] == 1 and calls["moderation"] == 0
    assert llm_called and _answered(entry, result)
    assert not _has_card(entry, result)


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ENTRIES)
@pytest.mark.parametrize("language,message", FIRST)
async def test_malformed_verdict_fails_over_instead_of_blocking(
    monkeypatch, entry, language, message
):
    _settings(monkeypatch)
    safety = ContentSafetyService()
    service = _service()
    post, calls = _http("safe.")  # both primary and secondary return a malformed first line
    with post, _patched(service, safety):
        result, llm_called, _ = await _run(entry, service, language, message)
    assert calls["openrouter"] >= 2, "primary and secondary must both have been tried"
    assert calls["moderation"] == 1, "OpenAI moderation failover must decide"
    assert llm_called and _answered(entry, result)


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ENTRIES)
@pytest.mark.parametrize("language,message", FIRST)
async def test_s6_with_blocking_category_still_blocks(monkeypatch, entry, language, message):
    _settings(monkeypatch)
    service = _service()
    post, _ = _http("unsafe\nS6,S1")
    with post, _patched(service, ContentSafetyService()):
        result, llm_called, _ = await _run(entry, service, language, message)
    assert not llm_called
    assert _blocked(entry, result)
    assert not _answered(entry, result)
