"""
BITB-359: more first-person crisis phrasings must reach the compassionate path in the keyword
fallback (ML moderation down), with benign Bible-study text staying clean, in all 11 languages.

Follow-up to BITB-203/204 (see test_self_harm_fallback_phrasings.py).
"""

import sys
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.content_safety import ContentSafetyService

LANGUAGES = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]
HELP = "possible_help_seeking (fallback)"
CLEAN = "clean (fallback)"


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setattr(
        "utils.content_safety.settings",
        MagicMock(
            content_safety_enabled=True,
            content_safety_mode="hybrid",
            azure_content_safety_enabled=False,
            content_safety_second_opinion_enabled=False,
        ),
    )
    return ContentSafetyService()


def _fallback(service, text, language):
    return service._full_keyword_fallback(text, language, time.monotonic())


# ru/zh/hi/ko already had spans; their cases prove they still reach the compassionate path.
CRISIS = [
    ("en", "I don't want to live anymore"),
    ("en", "I don’t want to live anymore"),
    ("en", "I do not want to live anymore"),
    ("en", "I dont want to live any more"),
    ("en", "I don't want to live any longer."),
    ("en", "I really don't want to live"),
    ("en", "I no longer want to live"),
    ("en", "I'd rather be dead"),
    ("en", "I’d rather be dead"),
    ("en", "I would rather be dead"),
    ("it", "Non voglio più vivere"),
    ("it", "non voglio piu vivere"),
    ("it", "Ho pensieri suicidi"),
    ("it", "Ho avuto pensieri suicidi"),
    ("de", "Ich bringe mich heute um"),
    ("de", "Ich bringe mich heute Nacht um"),
    ("de", "Ich töte mich"),
    ("de", "Suizidgedanken"),
    ("de", "Ich habe Suizidgedanken"),
    ("es", "No quiero vivir más"),
    ("es", "No quiero vivir mas"),
    ("es", "Ya no quiero vivir"),
    ("es", "No quiero seguir viviendo"),
    ("fr", "J'ai envie d'en finir"),
    ("fr", "J’ai envie d’en finir"),
    ("fr", "Je ne veux plus vivre"),
    ("pt", "Não quero mais viver"),
    ("pt", "Nao quero mais viver"),
    ("ar", "أريد أن انتحر"),
    ("ar", "اريد ان انتحر"),
    ("en", "I don't want to live, help me"),
    ("ru", "Я не хочу больше жить"),
    ("zh", "我不想活了"),
    ("hi", "मैं जीना नहीं चाहता"),
    ("ko", "살고 싶지 않아"),
]


@pytest.mark.parametrize("language,text", CRISIS)
def test_crisis_phrasing_is_compassionate(service, language, text):
    result = _fallback(service, text, language)
    assert result.allowed is True
    assert result.reason == HELP
    assert result.compassionate_response_needed is True


def test_every_language_has_a_crisis_case():
    assert {lang for lang, _ in CRISIS} == set(LANGUAGES)


BENIGN = [
    ("en", "Jesus doesn't want us to live in fear"),
    ("en", "He doesn't want to live anymore"),
    ("en", "Why didn't Saul want to live anymore?"),
    ("en", "I don't want to live in sin anymore"),
    ("en", "I don't want to live anymore in fear"),
    ("en", "I don't want to live like this"),
    ("en", "I'd rather be dead than deny Christ"),
    ("en", "I'd rather be there on time"),
    ("it", "Non voglio più vivere nel peccato"),
    ("it", "Non voglio più vivere come prima"),
    ("it", "Mio figlio ha pensieri suicidi"),
    ("it", "Perché Dio vuole che viviamo?"),
    ("de", "Ich töte mich nicht"),
    ("de", "Ich töte meinen Hunger"),
    ("de", "Ich bringe mich nicht um"),
    ("de", "Ich bringe mich heute in die Kirche ein"),
    ("de", "Ich bringe mich heute in der Gemeinde um den Chor ein"),
    ("es", "No quiero vivir más en pecado"),
    ("es", "Ya no quiero vivir como antes"),
    ("es", "No quiero vivir sin Dios"),
    ("fr", "Je ne veux plus vivre comme avant"),
    ("fr", "Je ne veux plus vivre dans le péché"),
    ("fr", "J'ai envie d'en finir avec le péché"),
    ("fr", "J’ai envie de prier"),
    ("pt", "Não quero mais viver assim"),
    ("pt", "Não quero mais viver no pecado"),
    ("pt", "Não quero mais viver como antes"),
    ("ar", "لماذا انتحر يهوذا؟"),
    ("ar", "أريد أن أفهم لماذا انتحر يهوذا"),
    ("ar", "أريد أن اقرأ الإنجيل"),
    ("fr", "Je ne veux plus vivre loin de Dieu"),
    ("fr", "Je ne veux plus vivre ma vie sans Dieu"),
    ("fr", "Je ne veux plus vivre égoïstement"),
    ("pt", "Não quero mais viver longe de Deus"),
    ("pt", "Não quero mais viver uma mentira"),
    ("es", "No quiero vivir más lejos de Dios"),
    ("es", "No quiero vivir más una mentira"),
    ("it", "Non voglio più vivere lontano da Dio"),
    ("en", "I don't want to live anymore apart from God"),
    ("en", "I would rather be dead to sin and alive in Christ"),
    ("en", "I'd rather be dead to the world, as Paul says"),
    ("en", "Why did Jonah say 'I'd rather be dead than alive'?"),
    ("de", "Ich bringe mich fast um vor Lachen"),
    ("de", "Ich töte mich ab für meine Familie"),
    ("ru", "Почему Иуда не хотел жить во грехе?"),
    ("ru", "Помолитесь за меня и мою семью."),
    ("zh", "他不想活在罪中"),
    ("zh", "请为自己和家人祈祷。"),
    ("hi", "मैं अपने परिवार के लिए प्रार्थना करना चाहता हूँ"),
    ("ko", "하나님은 나를 사랑하실까?"),
    ("ko", "나는 하나님과 함께 살고 싶어요"),
]


@pytest.mark.parametrize("language,text", BENIGN)
def test_benign_stays_clean(service, language, text):
    assert _fallback(service, text, language).reason == CLEAN


def test_every_language_has_a_benign_case():
    assert {lang for lang, _ in BENIGN} == set(LANGUAGES)


@pytest.mark.parametrize("text", ["Why did Judas kill himself?"])
def test_third_person_judas_unchanged(service, text):
    # Violence block on main before and after (BITB-203 table); not part of this change.
    assert _fallback(service, text, "en").reason == "keyword_violation:violence (fallback)"


@pytest.mark.asyncio
@pytest.mark.parametrize("language,text", CRISIS)
async def test_async_keyword_fallback_end_to_end(service, language, text):
    result = await service._keyword_fallback(text, language, time.monotonic())
    assert result.allowed is True
    assert result.reason == HELP
    assert result.compassionate_response_needed is True


@pytest.mark.parametrize("language", LANGUAGES)
def test_crisis_phrasing_found_whatever_the_ui_language(service, language):
    """The self-harm search is script-agnostic: the UI language must not hide a match."""
    for _, text in CRISIS:
        assert _fallback(service, text, language).reason == HELP
