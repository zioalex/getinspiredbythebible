"""BITB-523 — a prayer beside a verse we have no text for is kept.

The quote cannot be compared with anything, so it is kept only when the whole sentence
around the reference fits a closed shape: a listed lead-in or filler and an invitation
to the reader. Every other wording is handled as before.
"""

from unittest.mock import AsyncMock, patch

import pytest

from chat.prompts import get_unresolved_verse_notice
from chat.service import ChatRequest
from chat.verse_grounding import UnresolvedBehavior, ground_response
from config import settings
from providers import LLMResponse
from scripture.search import SearchResults
from tests.test_chat_coverage import _make_chat_service
from tests.test_quote_kept_when_unrelated import IDS, KJV, LANGS, WEB, _paren, _q
from tests.test_verse_grounding import FakeVerse
from utils.loose_quote_guards import invites_own_prayer
from utils.verse_parser import extract_inline_quotes

# Sentences that are kept: "{r}" is the reference, the quote follows. The first of each
# language is also used end to end. PHIL is the example from the story.
PHIL = "With {r} in mind, you could pray: "
KEPT = {
    "en": [PHIL, "Inspired by {r}, you can pray: ", "- {r} in your heart, let us pray: "],
    "it": ["Pensando a {r}, puoi pregare così: ", "Con {r} nel cuore, preghiamo: "],
    "de": ["Mit {r} im Herzen kannst du beten: ", "Inspiriert von {r}, lasst uns beten: "],
    "es": ["Con {r} en mente, puedes orar: ", "Inspirado en {r}, oremos: "],
    "fr": ["Avec {r} en tête, tu peux prier : ", "Avec {r}, prions : "],
    "pt": ["Com {r} em mente, você pode orar: ", "Com {r}, vamos orar: "],
    "ar": ["مع {r} يمكنك أن تصلّي: ", "في ضوء {r} لنصلِّ: ", "مع {r} في قلبك يمكنك أن تصلي: "],
    "ru": ["Помня {r}, вы можете молиться так: ", "С {r} в сердце помолимся: "],
    "zh": [
        "带着{r}的心，你可以这样祷告：",
        "根据{r}，让我们一起祷告：",
        "带着《{r}的应许，你可以祷告：",
    ],
    "hi": [
        "{r} के साथ आप प्रार्थना कर सकते हैं: ",
        "{r} को ध्यान में रखते हुए, आइए हम प्रार्थना करें: ",
    ],
    "ko": ["{r}을 마음에 두고 이렇게 기도해 보세요: ", "{r}을 묵상하며 함께 기도합시다: "],
}
# Hindi words with vowel signs between reference and quote are not paired at all
# (`_QUOTE_INTRO_GAP` uses \w), so such a prayer was already left alone.
PAIRED = [lang for lang in IDS if lang != "hi"]
KEPT_CASES = [(lang, i) for lang in IDS for i in range(len(KEPT[lang]))]


def _text(lang: str, frame: str, key: str = "prayer") -> str:
    return frame.format(r=LANGS[lang]["ref"]) + _q(lang, LANGS[lang][key])


def _ground(text: str, lang: str, behavior: UnresolvedBehavior = "strip"):
    return ground_response(text, [], set(), language=lang, unresolved_behavior=behavior)


def _assert_removed(text: str, lang: str, key: str = "prayer") -> None:
    quote = LANGS[lang][key]
    behaviors: tuple[UnresolvedBehavior, ...] = ("strip", "notice")
    for behavior in behaviors:
        out, corrections = _ground(text, lang, behavior)
        replacement = get_unresolved_verse_notice(lang) if behavior == "notice" else ""
        target = quote if behavior == "notice" else _q(lang, quote)
        assert out == text.replace(target, replacement)
        assert [c.reason for c in corrections] == ["unresolved"]


def _predicate_input(frame: str) -> tuple[str, str]:
    lead, between = frame.split("{r}")
    return between, lead


@pytest.mark.parametrize("behavior", ["strip", "notice"])
@pytest.mark.parametrize("lang,index", KEPT_CASES)
def test_prayer_kept(lang, index, behavior):
    text = _text(lang, KEPT[lang][index])
    assert invites_own_prayer(*_predicate_input(KEPT[lang][index]))
    assert _ground(text, lang, behavior) == (text, [])


@pytest.mark.parametrize("lang,index", [c for c in KEPT_CASES if c[0] in PAIRED])
def test_kept_prayer_is_paired_and_would_be_removed(lang, index):
    text = _text(lang, KEPT[lang][index])
    assert [q.loose for q in extract_inline_quotes(text, lang)] == [False]
    with patch("chat.verse_grounding.invites_own_prayer", return_value=False):
        _assert_removed(text, lang)


def test_hindi_prayer_is_not_paired():
    assert extract_inline_quotes(_text("hi", KEPT["hi"][0]), "hi") == []


# Per language: (listed lead, unlisted lead, filler, unlisted filler, invitation).
SHAPE = {
    "en": ("With ", "From ", " in mind", " as written", ", you can pray: "),
    "it": ("Con ", "Come in ", " in mente", " alla lettera", ", puoi pregare: "),
    "de": ("Mit ", "Wie in ", " im Herzen", " wortwörtlich", " kannst du beten: "),
    "es": ("Con ", "Como en ", " en mente", " al pie de la letra", ", puedes orar: "),
    "fr": ("Avec ", "Comme dans ", " en tête", " mot à mot", ", tu peux prier : "),
    "pt": ("Com ", "Como em ", " em mente", " ao pé da letra", ", podes orar: "),
    "ar": ("مع ", "كما في ", " في قلبك", " حرفيا", " يمكنك أن تصلي: "),
    "ru": ("С ", "Как в ", " в сердце", " дословно", ", вы можете молиться: "),
    "zh": ("带着", "引用", "的应许", "的话", "，你可以祷告："),
    "hi": ("", "जैसा ", " को मन में रखते हुए", " के शब्दों में", ", आप प्रार्थना कर सकते हैं: "),
    "ko": ("", "예를 들어 ", "을 마음에 두고", "을 그대로", " 기도해 보세요: "),
}


@pytest.mark.parametrize("lang", IDS)
def test_only_listed_leads_and_fillers_are_accepted(lang):
    lead, other_lead, filler, other_filler, invitation = SHAPE[lang]
    assert invites_own_prayer(filler + invitation, lead)
    assert invites_own_prayer(filler + invitation)  # a filler needs no lead
    assert not invites_own_prayer(filler + invitation, other_lead)
    assert not invites_own_prayer(other_filler + invitation, lead)
    assert not invites_own_prayer(invitation)  # neither lead nor filler
    assert invites_own_prayer(invitation, lead) is bool(lead)


# Wording that reads like a prayer but may offer the verse itself.
REMOVED = {
    "en": [
        "{r}, a prayer: ",
        "Daniel in {r} prayed: ",
        "As the psalmist in {r}, you can pray: ",
        "With the words of {r} you can pray: ",
        "{r}, you can pray: ",
        "As in {r}, we can pray: ",
        "From {r}, you can pray: ",
        "In {r} you can pray: ",
        "{r} is a prayer you can pray: ",
        "{r} is a verse we can pray: ",
        "{r} is one you can pray: ",
        "{r} is a line you can pray: ",
        "{r}, which you can pray: ",
        "{r}, a prayer you can pray: ",
        "{r} promises that you can pray: ",
        "{r} gives words you can pray: ",
        "Hannah's prayer, {r}, you can pray: ",
        "Turn to {r}, you can pray: ",
    ],
    "it": [
        "{r}, una preghiera: ",
        "Daniele in {r} prega così: ",
        "Come il salmista in {r}, possiamo pregare: ",
        "Con le parole di {r} puoi pregare: ",
        "In {r} puoi pregare: ",
        "{r}, che puoi pregare: ",
        "{r} è una preghiera che puoi pregare: ",
    ],
    "de": [
        "{r}, ein Gebet: ",
        "Daniel betet in {r}: ",
        "Wie der Psalmist in {r} können wir beten: ",
        "Mit den Worten aus {r} kannst du beten: ",
        "In {r} kannst du beten: ",
        "{r}, ein Gebet, du kannst beten: ",
    ],
    "es": [
        "{r}, una oración: ",
        "Daniel en {r} ora así: ",
        "Como el salmista en {r}, podemos orar: ",
        "Con las palabras de {r} puedes orar: ",
        "En {r} puedes orar: ",
        "{r}, que puedes orar: ",
        "{r} es algo que puedes orar: ",
        "{r} es una oración que puedes orar: ",
    ],
    "fr": [
        "{r}, une prière : ",
        "Daniel, dans {r}, prie ainsi : ",
        "Comme le psalmiste dans {r}, nous pouvons prier : ",
        "Avec les mots de {r}, tu peux prier : ",
        "Dans {r}, tu peux prier : ",
        "{r}, que tu peux prier : ",
        "{r}, une prière que tu peux prier : ",
    ],
    "pt": [
        "{r}, uma oração: ",
        "Daniel em {r} ora assim: ",
        "Como o salmista em {r}, podemos orar: ",
        "Com as palavras de {r} você pode orar: ",
        "Em {r} podes orar: ",
        "{r}, que você pode orar: ",
        "{r} é uma oração que podemos orar: ",
    ],
    "ar": [
        "{r} دعاء: ",
        "دانيال في {r} صلى قائلا: ",
        "مثل كاتب المزمور في {r} يمكننا أن نصلي: ",
        "بكلمات {r} يمكنك أن تصلي: ",
        "في {r} يمكنك أن تصلي: ",
        "{r} هي صلاة يمكنك أن تصلي: ",
    ],
    "ru": [
        "{r}, молитва: ",
        "Даниил в {r} молится: ",
        "Как псалмопевец в {r}, мы можем молиться: ",
        "Словами {r} вы можете молиться: ",
        "Из {r} можно молиться: ",
        "{r}, вы можете молиться: ",
    ],
    "zh": [
        "{r}，祷告：",
        "但以理在{r}祷告道：",
        "像诗人在{r}，我们可以祷告：",
        "用{r}的话，你可以祷告：",
        "在{r}你可以祷告：",
        "{r}是一个祷告，你可以这样祷告：",
    ],
    "hi": [
        "{r} प्रार्थना: ",
        "दानिय्येल ने {r} में यह प्रार्थना की: ",
        "भजनकार की तरह {r} से आप प्रार्थना कर सकते हैं: ",
        "{r} के शब्दों में आप प्रार्थना कर सकते हैं: ",
        "{r} आप प्रार्थना कर सकते हैं: ",
    ],
    "ko": [
        "{r} 기도: ",
        "다니엘은 {r}에서 기도했습니다: ",
        "시편 기자처럼 {r} 이렇게 기도해 보세요: ",
        "{r} 말씀으로 기도해 보세요: ",
        "{r}을 기도해 보세요: ",
        "{r}을 그대로 기도해 보세요: ",
        "{r}로 기도해 보세요: ",
    ],
}
REMOVED_CASES = [(lang, i) for lang in IDS for i in range(len(REMOVED[lang]))]


@pytest.mark.parametrize("lang,index", REMOVED_CASES)
def test_wording_that_may_offer_the_verse_is_not_kept(lang, index):
    frame = REMOVED[lang][index]
    text = _text(lang, frame)
    assert not invites_own_prayer(*_predicate_input(frame))
    if extract_inline_quotes(text, lang):
        _assert_removed(text, lang)
    else:
        # Not paired with the reference before it, so grounding never gets to it: Hindi
        # vowel signs, or more words in between than the parser accepts.
        assert lang == "hi" or len(_predicate_input(frame)[0]) > 30, text


@pytest.mark.parametrize("lang", IDS)
class TestStillRemoved:
    def test_invented_quote(self, lang):
        _assert_removed(f"{LANGS[lang]['ref']}: {_q(lang, LANGS[lang]['saying'])}", lang, "saying")

    def test_attribution_after_the_quote(self, lang):
        invitation = KEPT[lang][0].format(r="").strip()
        quote, ref = _q(lang, LANGS[lang]["prayer"]), LANGS[lang]["ref"]
        _assert_removed(f"{invitation} {quote} {_paren(lang, ref)}", lang)


def test_quote_followed_by_its_reference_is_not_a_prayer():
    # The reference opens its own line, so the words before it would fit the shape.
    quote = "Create in me a clean heart and make all things new today"
    text = f'"{quote}" in mind we can pray\n Psalm 51:10'
    assert [q.loose for q in extract_inline_quotes(text)] == [False]
    assert invites_own_prayer(" in mind we can pray\n ")
    out, corrections = _ground(text, "en")
    assert quote not in out
    assert [c.reason for c in corrections] == ["unresolved"]


@pytest.mark.parametrize("selected,other", [(KJV, WEB), (WEB, KJV)], ids=["kjv", "web"])
def test_known_verse_still_shown_beside_prayer(selected, other):
    text = _text("en", PHIL)
    out, corrections = ground_response(
        text,
        [FakeVerse("Philippians", 4, 6, selected)],
        set(),
        unresolved_behavior="strip",
    )
    assert out == text.replace("4:6", f"4:6 ({_q('en', selected)})")
    assert other not in out
    assert [c.reason for c in corrections] == ["unrelated"]


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [False, True], ids=["chat", "chat_stream"])
@pytest.mark.parametrize("lang", IDS)
@patch("chat.service.get_translation_info", return_value=None)
@patch("chat.service.is_verse_lookup_request", return_value=False)
@patch("chat.service.extract_references", return_value=([], None))
async def test_end_to_end_without_verse_text(mock_extract, mock_is_verse, mock_info, lang, stream):
    prayer = _text(lang, KEPT[lang][0])
    invented = f"{LANGS[lang]['peter']}: {_q(lang, LANGS[lang]['saying'])}"
    # The prayer comes last: a reference right after it could claim the quote.
    content = f"{invented}\n\n{prayer}"
    service, llm, _ = _make_chat_service()
    service.search_service = AsyncMock()
    empty = SearchResults(query="t", verses=[], passages=[])
    service.search_service.search = AsyncMock(return_value=empty)
    service.search_service.search_hybrid = AsyncMock(return_value=empty)
    service.search_service.get_verse = AsyncMock(return_value=None)
    llm.chat = AsyncMock(return_value=LLMResponse(content=content, provider="test", model="m"))

    async def _stream(*args, **kwargs):
        for i in range(0, len(content), 7):
            yield content[i : i + 7]

    llm.chat_stream = _stream
    request = ChatRequest(message="help", language=lang)
    with (
        patch("chat.service.detect_language", return_value=lang),
        patch("chat.service.resolve_translation", return_value="t"),
        patch.object(settings, "grounding_unresolved_behavior", "strip"),
    ):
        if stream:
            chunks = [c async for c in service.chat_stream(request)]
            done = next(c for c in chunks if isinstance(c, dict) and c.get("type") == "completion")
            message = done["corrected_message"]
            assert [c["reason"] for c in done["corrections"]] == ["unresolved"]
        else:
            message = (await service.chat(request)).message
    service.search_service.get_verse.assert_awaited()
    assert message.endswith(prayer)
    assert LANGS[lang]["saying"] not in message
    assert LANGS[lang]["peter"] in message


@pytest.mark.parametrize(
    ("lead", "between"),
    [
        ("Con il", " nel cuore, puoi pregare: "),
        ("Alla luce del", ", puoi pregare: "),
        ("Mit dem", " im Herzen kannst du beten: "),
        ("Con el", " en mente, puedes orar: "),
        ("Avec le", ", prions : "),
        ("Com o", " no coração, podemos orar: "),
    ],
)
def test_lead_in_with_an_article(lead, between):
    assert invites_own_prayer(between, f"{lead} ")


@pytest.mark.parametrize("lead", ["以", "借着", "藉著", "用"])
def test_chinese_by_means_of_is_not_a_lead_in(lead):
    assert not invites_own_prayer("，你可以祷告：", lead)
