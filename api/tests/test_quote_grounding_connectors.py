"""BITB-502 — quotations introduced by connecting words after a reference.

`여호수아 1:9에서는 "…"` or `John 3:16, which says, "…"` were not paired with their
reference, so an invented quote reached the saved answer. A long quote that follows
a reference in the same sentence is now paired (``InlineQuote.loose``) and compared
with the selected translation's text. A mismatch is counted and logged; the answer
is never changed.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from chat.service import ChatRequest
from chat.verse_grounding import count_checked_quotes, ground_response
from providers import LLMResponse
from scripture.search import SearchResults, VerseResult
from tests.test_chat_coverage import _make_chat_service
from tests.test_verse_grounding import FakeVerse
from utils import loose_mismatches
from utils import translation_registry as tr
from utils.verse_parser import extract_inline_quotes

KO_WRONG = "나 여호와가 너와 함께 함을 기억하고 모든 민족과 왕의 앞에서 네게 담대함을 주리라"
KO_JOSHUA = (
    "내가 네게 명령한 것이 아니냐 강하고 담대하라 두려워하지 말며 놀라지 말라 "
    "네가 어디로 가든지 네 하나님 여호와가 너와 함께 하느니라 하시니라"
)

# (lang, text before the quote, quoted text the model wrote, reference, canonical verse)
CASES = [
    (
        "en",
        "**2 Corinthians 1:4**, which says, ",
        "God cheers us up in every hardship so that we may cheer others",
        ("2 Corinthians", 1, 4),
        "Who comforteth us in all our tribulation, that we may be able to comfort them.",
    ),
    (
        "it",
        "**Romani 12:12**, ci viene ricordato che dobbiamo ",
        "essere sempre felici, sopportare tutto e pregare senza sosta",
        ("Romans", 12, 12),
        "Siate lieti nella speranza, forti nella tribolazione, perseveranti nella preghiera.",
    ),
    (
        "de",
        "In **2. Korinther 1,4** heißt es dazu, dass Gott ",
        "uns in jeder Not aufrichtet, damit wir andere aufrichten können",
        ("2 Corinthians", 1, 4),
        "Der uns tröstet in aller unsrer Trübsal, daß wir auch trösten können, die da sind.",
    ),
    (
        "es",
        "En Romanos 12:12, se nos recuerda que debemos ",
        "estar siempre contentos, aguantar todo y orar sin descanso",
        ("Romans", 12, 12),
        "Gozosos en la esperanza; sufridos en la tribulación; constantes en la oración.",
    ),
    (
        "fr",
        "**Romains 12:12**, il nous est rappelé qu’il faut ",
        "rester toujours joyeux, tout supporter et prier sans cesse",
        ("Romans", 12, 12),
        "Réjouissez-vous en espérance. Soyez patients dans l'affliction.",
    ),
    (
        "pt",
        "**Romanos 12:12**, somos lembrados de que devemos ",
        "estar sempre contentes, suportar tudo e orar sem parar",
        ("Romans", 12, 12),
        "Alegrai-vos na esperança, sede pacientes na tribulação, perseverai na oração.",
    ),
    (
        "ar",
        "في **مزمور 57:1** نقرأ أنَّ داود قال ",
        "ارحمني يا رب لأني ألجأ إليك وأختبئ عندك حتى تنتهي الشدة",
        ("Psalms", 57, 1),
        "ارحمني يا الله ارحمني لأنه بك احتمت نفسي وبظل جناحيك أحتمي",
    ),
    (
        "ru",
        "**Римлянам 12:12** напоминает нам о том, что надо ",
        "всегда веселиться, всё терпеть и молиться без остановки",
        ("Romans", 12, 12),
        "Утешайтесь надеждою; в скорби будьте терпеливы, в молитве постоянны.",
    ),
    (
        "zh",
        "**彼得前书 5:10** 中所说：",
        "赐恩典的神必在你们受苦之后亲自坚固你们",
        ("1 Peter", 5, 10),
        "那赐诸般恩典的神曾在基督里召你们，得享他永远的荣耀。",
    ),
    (
        "hi",
        "भजन संहिता 31:7 में, जहाँ लिखा है: ",
        "मैं तेरी दया से खुश रहूँगा क्योंकि तूने मेरे सारे दुखों को देखा है",
        ("Psalms", 31, 7),
        "मैं तेरी करुणा से मगन और आनन्दित हूँ, क्योंकि तूने मेरे दुःख पर दृष्टि की है।",
    ),
    ("ko", "여호수아 1:9에서는 ", KO_WRONG, ("Joshua", 1, 9), KO_JOSHUA),
]
IDS = [c[0] for c in CASES]


def _quote(lang: str, text: str) -> str:
    return f"“{text}”" if lang == "zh" else f'"{text}"'


def _ground(text: str, ref: tuple[str, int, int], canonical: str, **kwargs):
    book, chapter, verse = ref
    return ground_response(
        text,
        [FakeVerse(book, chapter, verse, canonical)],
        {(book.lower(), chapter, verse)},
        **kwargs,
    )


@pytest.mark.parametrize("lang,lead,quoted,ref,canonical", CASES, ids=IDS)
class TestConnectorIntroducedQuotes:
    def test_detected_as_loose(self, lang, lead, quoted, ref, canonical):
        text = lead + _quote(lang, quoted)
        (q,) = extract_inline_quotes(text)
        assert q.loose
        assert q.quoted_text == quoted
        assert (q.reference.book, q.reference.chapter, q.reference.verse_start) == ref
        assert text[q.span[0] : q.span[1]] == quoted

    def test_mismatch_reported_but_text_unchanged(self, lang, lead, quoted, ref, canonical):
        text = lead + _quote(lang, quoted) + " — Amen"
        out, corrections = _ground(text, ref, canonical, language=lang)
        assert out == text
        (c,) = corrections
        assert (c.reason, c.applied, c.loose) == ("mismatched", False, True)
        assert (c.original_quote, c.corrected_quote) == (quoted, canonical)

    @pytest.mark.parametrize(
        "tail",
        [" as Paul writes in Rom. 8:28.", " as Paul writes in Romans 8.", " (8장 28절 참조)."],
        ids=["abbreviated", "chapter-only", "korean-jang-jeol"],
    )
    def test_partial_later_citation_never_overwrites(
        self, lang, lead, quoted, ref, canonical, tail
    ):
        text = lead + _quote(lang, ROMANS_8_28) + tail
        out, corrections = _ground(text, ref, canonical, language=lang)
        assert out == text
        assert all(not c.applied for c in corrections)

    async def test_mismatch_is_counted_and_logged(self, lang, lead, quoted, ref, canonical):
        text = lead + _quote(lang, quoted)
        service, _, _ = _make_chat_service()
        with (
            patch("chat.service.verse_grounding_loose_mismatches_counter") as loose,
            patch("chat.service.verse_grounding_corrections_counter") as rewritten,
            patch("chat.service.verse_grounding_paraphrase_detections_counter") as paraphrased,
            patch("chat.service.verse_grounding_quotes_checked_counter") as checked,
            patch("chat.service.logger") as log,
        ):
            out, _ = await service._apply_verse_grounding(
                text, None, "t", lang, resolved_verses=[FakeVerse(*ref, canonical)]
            )
        assert out == text
        loose.add.assert_called_once_with(
            1, {"language": lang, "reason": "fabricated", "book": ref[0]}
        )
        checked.add.assert_called_once_with(1, {"language": lang})
        rewritten.add.assert_not_called()
        paraphrased.add.assert_not_called()
        log.info.assert_called_once()
        log.warning.assert_not_called()

    def test_faithful_quote_unchanged(self, lang, lead, quoted, ref, canonical):
        text = lead + _quote(lang, canonical)
        assert _ground(text, ref, canonical) == (text, [])

    def test_partial_quote_unchanged(self, lang, lead, quoted, ref, canonical):
        partial = canonical[: max(len(canonical) * 3 // 4, 16)]
        text = lead + _quote(lang, partial)
        assert len(extract_inline_quotes(text)) == 1
        assert _ground(text, ref, canonical) == (text, [])

    @pytest.mark.parametrize("behavior", ["keep", "strip", "notice"])
    def test_no_canonical_text_means_no_edit_and_no_correction(
        self, lang, lead, quoted, ref, canonical, behavior
    ):
        text = lead + _quote(lang, quoted)
        out = ground_response(
            text, [], set(), unresolved_behavior=behavior, language=lang, paraphrase_mode="append"
        )
        assert out == (text, [])
        assert count_checked_quotes(text, []) == 0

    def test_quote_in_another_sentence_or_list_item_ignored(
        self, lang, lead, quoted, ref, canonical
    ):
        intro = lead.rstrip(" :：")
        stop = {"zh": "。", "hi": "। ", "ar": "؟ "}.get(lang, ". ")
        for between in (stop, "\n", "\n- ", "; ", "； "):
            text = f"{intro}{between}{_quote(lang, quoted)}"
            assert all(not q.loose for q in extract_inline_quotes(text)), repr(between)

    def test_short_quote_ignored(self, lang, lead, quoted, ref, canonical):
        short = "神爱世人，甚至赐下" if lang == "zh" else quoted[:25]
        assert extract_inline_quotes(lead + _quote(lang, short)) == []


LONG = "this is a long invented sentence that is not any verse at all"


@pytest.mark.parametrize(
    "text",
    [
        # second reference between the first one and the quote
        f'John 3:16, like Romans 5:8, tells us that "{LONG}"',
        f'John 3:16, as chapter 4 also shows, tells us "{LONG}"',
        # too far
        f'John 3:16 is my favorite verse of all and our old pastor once said "{LONG}"',
        # another quote in between
        f'John 3:16 is called "the gospel" and also "{LONG}"',
        f'《约翰福音》3:16 被称为「福音」，也有人说“{"神" * 20}”',
        # reference after the quote is out of scope
        f'"{LONG}" is what you may remember having once heard from John 3:16',
    ],
    ids=["second-ref", "digit", "too-far", "other-quote", "zh-other-quote", "quote-first"],
)
def test_uncertain_pairing_left_alone(text):
    assert extract_inline_quotes(text) == []


@pytest.mark.parametrize(
    "length,quoted,paired",
    [
        (29, "a" * 29, False),
        (30, "a" * 30, True),
        (11, "神" * 11, False),
        (12, "神" * 12, True),
    ],
)
def test_minimum_quote_length(length, quoted, paired):
    assert len(quoted) == length
    assert bool(extract_inline_quotes(f'John 3:16 shows us that "{quoted}"')) is paired


def test_strict_pairing_of_later_reference_wins():
    (q,) = extract_inline_quotes(f'John 3:16 shows us that "{LONG}" (Romans 8:28)')
    assert str(q.reference) == "Romans 8:28"
    assert not q.loose


def test_reference_in_an_earlier_sentence_does_not_block():
    (q,) = extract_inline_quotes(f'See Psalm 23:1. John 3:16 shows us that "{LONG}"')
    assert str(q.reference) == "John 3:16"
    assert q.loose


def test_strict_pairing_is_not_marked_loose():
    (q,) = extract_inline_quotes(f'2. Korinther 1,4 steht geschrieben: "{LONG}"')
    assert str(q.reference) == "2 Corinthians 1:4"
    assert not q.loose


# ---------------------------------------------------------------------------
# Guards: a long quote that merely follows a reference must be left alone
# ---------------------------------------------------------------------------

BOOKS = {
    "en": None,
    "it": tr.ENGLISH_TO_ITALIAN,
    "de": tr.ENGLISH_TO_GERMAN,
    "es": tr.ENGLISH_TO_SPANISH,
    "fr": tr.ENGLISH_TO_FRENCH,
    "pt": tr.ENGLISH_TO_PORTUGUESE,
    "ar": tr.ENGLISH_TO_ARABIC,
    "ru": tr.ENGLISH_TO_RUSSIAN,
    "zh": tr.ENGLISH_TO_CHINESE,
    "hi": tr.ENGLISH_TO_HINDI,
    "ko": tr.ENGLISH_TO_KOREAN,
}
ROMANS_8_28 = "all things work together for good to them that love God, to them who are called"

# lang: (ref, later-reference tail, gap naming another book, [denial, prayer, user saying, feeling])
GUARDS = {
    "en": (
        "John 3:16",
        " as Paul writes to the church in {} 8:28.",
        " is like what Paul says in {} that ",
        [" does not say ", " lets you pray ", " means you can say ", " may make you feel "],
    ),
    "it": (
        "Giovanni 3:16",
        " come scrive Paolo in {} 8:28.",
        " come dice Paolo in {} cioè ",
        [" non dice che ", " invita a pregare così ", " ma tu puoi dire ", " se ti senti solo "],
    ),
    "de": (
        "Johannes 3,16",
        " wie Paulus in {} 8,28 schreibt.",
        " wie Paulus an die {} schreibt ",
        [" sagt nicht etwa ", " lädt ein zu beten ", " und du kannst sagen ", " wenn du fühlst "],
    ),
    "es": (
        "Juan 3:16",
        " como escribe Pablo en {} 8:28.",
        " como Pablo en {} dice que ",
        [" no dice que ", " invita a orar así ", " y puedes decir ", " si sientes que "],
    ),
    "fr": (
        "Jean 3:16",
        " comme Paul l’écrit en {} 8:28.",
        " comme Paul dans {} dit que ",
        [" ne dit pas que ", " invite à prier ainsi ", " et tu peux dire ", " si tu ressens "],
    ),
    "pt": (
        "João 3:16",
        " como Paulo escreve em {} 8:28.",
        " lembra o que Paulo diz em {} que ",
        [" não diz que ", " convida a orar assim ", " e você pode dizer ", " se você sente "],
    ),
    "ar": (
        "يوحنا 3:16",
        " كما يكتب بولس في {} 8:28.",
        " يشبه قول بولس في {} إن ",
        [" لا يقول إن ", " يدعوك للصلاة قائلا ", " ويمكنك أن تقول ", " عندما تشعر أن "],
    ),
    "ru": (
        "Иоанна 3:16",
        " как пишет Павел в {} 8:28.",
        " как Павел к {} о том что ",
        [" не говорит что ", " зовет молиться так ", " и вы можете сказать ", " и ваши чувства "],
    ),
    "zh": (
        "约翰福音 3:16",
        "保罗也在{} 8:28这样写道。",
        "让人想到保罗在{}里说的",
        ["并没有说", "教我们这样祷告", "所以你可以说", "当你感到"],
    ),
    "hi": (
        "यूहन्ना 3:16",
        " जैसा पौलुस {} 8:28 में लिखता है।",
        " जैसे {} में पौलुस कि ",
        [
            " यह नहीं कहता कि ",
            " से यह प्रार्थना करें ",
            " से आप कह सकते हैं ",
            " जब आप महसूस करें ",
        ],
    ),
    "ko": (
        "요한복음 3:16",
        " 라고 바울도 {} 8:28에 씁니다.",
        "은 바울이 {}에서 한 말처럼 ",
        [
            "은 이렇게 말하지 않습니다 ",
            "으로 이렇게 기도하세요 ",
            " 앞에서 고백해 보세요 ",
            "에서 느끼듯 ",
        ],
    ),
}
# Chinese uses no spaces; other languages quote with the marks in _quote().
LONG_BY_LANG = {lang: quoted for lang, _, quoted, _, _ in CASES}


def _romans(lang: str) -> str:
    table = BOOKS[lang]
    return "Romans" if table is None else table["Romans"]


@pytest.mark.parametrize("lang", list(GUARDS))
class TestLooseGuards:
    def _text(self, lang: str, gap: str) -> str:
        return GUARDS[lang][0] + gap + _quote(lang, LONG_BY_LANG[lang])

    def test_later_reference_in_the_same_sentence(self, lang):
        ref, tail, _, _ = GUARDS[lang]
        lead = next(c[1] for c in CASES if c[0] == lang)
        text = lead + _quote(lang, LONG_BY_LANG[lang]) + tail.format(_romans(lang))
        # The strict rule may still bind the quote to the later reference, never the loose one.
        assert all(not q.loose for q in extract_inline_quotes(text, lang))

    def test_later_reference_after_cf_or_in_parentheses(self, lang):
        lead = next(c[1] for c in CASES if c[0] == lang)
        for tail in (" (cf. {} 8:28).", " (vgl. {} 8:28)", " — {} 8:28"):
            text = lead + _quote(lang, LONG_BY_LANG[lang]) + " text" + tail.format(_romans(lang))
            assert all(not q.loose for q in extract_inline_quotes(text, lang)), tail

    def test_later_reference_in_the_next_sentence_still_pairs(self, lang):
        lead = next(c[1] for c in CASES if c[0] == lang)
        stop = "。" if lang == "zh" else ". "
        text = f"{lead}{_quote(lang, LONG_BY_LANG[lang])}{stop}Amen {_romans(lang)} 8:28."
        assert [q.loose for q in extract_inline_quotes(text, lang)] == [True]

    def test_quote_faithful_to_another_resolved_verse_is_left(self, lang):
        _, lead, _, ref, canonical = next(c for c in CASES if c[0] == lang)
        text = lead + _quote(lang, ROMANS_8_28)
        verses = [FakeVerse(*ref, canonical), FakeVerse("Romans", 8, 28, ROMANS_8_28)]
        assert ground_response(text, verses, set(), language=lang) == (text, [])
        assert count_checked_quotes(text, verses, lang) == 0

    def test_another_book_named_in_the_gap(self, lang):
        gap = GUARDS[lang][2].format(_romans(lang))
        assert extract_inline_quotes(self._text(lang, gap), lang) == []

    def test_guard_cases_would_pair_without_the_guards(self, lang, monkeypatch):
        """Keeps the tests below honest: only the guards reject these texts."""
        monkeypatch.setattr("utils.verse_parser.has_guard_word", lambda *a: False)
        monkeypatch.setattr("utils.verse_parser._names_another_book", lambda *a: False)
        _, _, other_book, words = GUARDS[lang]
        for gap in (other_book.format(_romans(lang)), *words):
            text = self._text(lang, gap)
            assert [q.loose for q in extract_inline_quotes(text, lang)] == [True], text

    @pytest.mark.parametrize("kind", [0, 1, 2, 3], ids=["denial", "prayer", "saying", "feeling"])
    def test_guard_word(self, lang, kind):
        text = self._text(lang, GUARDS[lang][3][kind])
        assert all(not q.loose for q in extract_inline_quotes(text, lang)), text

    def test_guard_word_before_the_reference_in_the_same_sentence(self, lang):
        denial = GUARDS[lang][3][0].strip()
        lead = next(c[1] for c in CASES if c[0] == lang)
        text = f"{denial} {lead}{_quote(lang, LONG_BY_LANG[lang])}"
        assert extract_inline_quotes(text, lang) == []

    def test_guard_word_in_an_earlier_sentence_does_not_block(self, lang):
        denial = GUARDS[lang][3][0].strip()
        lead = next(c[1] for c in CASES if c[0] == lang)
        stop = "。" if lang == "zh" else ". "
        text = f"{denial}{stop}{lead}{_quote(lang, LONG_BY_LANG[lang])}"
        assert [q.loose for q in extract_inline_quotes(text, lang)] == [True]

    def test_closing_mark_of_a_multiline_quote(self, lang):
        lead = next(c[1] for c in CASES if c[0] == lang)
        # zh: Han characters may precede an opening mark, so end the earlier quote with 。
        intro = lead + "他们。" if lang == "zh" else lead.rstrip(" ,:：")
        text = f'"Amen\n{intro}" {LONG_BY_LANG[lang]} "'
        assert extract_inline_quotes(text, lang) == []

    def test_markup_breaks_the_gap(self, lang):
        ref = GUARDS[lang][0]
        quoted = _quote(lang, LONG_BY_LANG[lang])
        for text in (f"<!-- VERSES: {ref} --> {quoted}", f"| {ref} | {quoted} |"):
            assert extract_inline_quotes(text, lang) == [], text


@pytest.mark.parametrize(
    "text",
    [
        f'John 3:16 reminds us that "{ROMANS_8_28}" (see also Romans 8:28).',
        f"Johannes 3,16 erinnert uns daran, dass „{ROMANS_8_28}“, wie es in Römer 8,28 steht.",
        f"约翰福音 3:16 提醒我们“{'神' * 20}”，正如保罗在罗马书 8:28所写。",
    ],
    ids=["en-see-also", "de-low-quotes", "zh-curly"],
)
def test_reported_overwrite_cases(text):
    assert all(not q.loose for q in extract_inline_quotes(text))


def test_chinese_straight_quote_directly_after_a_han_character_pairs():
    (q,) = extract_inline_quotes(f'约翰福音 3:16 中说"{"神" * 14}"', "zh")
    assert q.loose


def test_portuguese_no_is_not_a_negation():
    text = f'João 3:16 está no coração do evangelho "{LONG}"'
    assert [q.loose for q in extract_inline_quotes(text, "pt")] == [True]
    assert extract_inline_quotes(f'John 3:16 is no promise that "{LONG}"', "en") == []


def test_same_book_named_in_the_gap_still_pairs():
    (q,) = extract_inline_quotes(f'En Job 16:5, Job dice "{LONG}"', "es")
    assert q.loose


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [False, True], ids=["chat", "chat_stream"])
@pytest.mark.parametrize("canonical,translation", [(KO_JOSHUA, "korean"), ("강" * 40, "other")])
@patch("chat.service.detect_language", return_value="ko")
@patch("chat.service.get_translation_info", return_value=None)
@patch("chat.service.is_verse_lookup_request", return_value=False)
@patch("chat.service.extract_references", return_value=([], None))
async def test_korean_connector_quote_detected_end_to_end(
    mock_extract, mock_is_verse, mock_info, mock_detect, canonical, translation, stream
):
    """fit-021: compared with the selected translation and counted; the answer is unchanged."""
    # The sentence of the real answer, with the sentences around it.
    sentence = (
        "당신의 고난 속에서 의미를 찾는 일은 매우 어려울 수 있지만, 성경에는 도움을 주는 많은 "
        '말씀이 있습니다. 예를 들어, 여호수아 1:9에서는 "{}"라고 말씀하고 있습니다. '
        "이 말씀은 하나님께서 항상 우리와 함께 계심을 알려줍니다."
    )
    content = sentence.format(KO_WRONG)
    service, llm, _ = _make_chat_service()
    service.search_service = AsyncMock()
    empty = SearchResults(query="t", verses=[], passages=[])
    service.search_service.search = AsyncMock(return_value=empty)
    service.search_service.search_hybrid = AsyncMock(return_value=empty)

    async def _get_verse(book, chapter, verse, requested=None, *a, **kw):
        assert (book, chapter, verse, requested) == ("Joshua", 1, 9, translation)
        return VerseResult(
            reference="Joshua 1:9",
            text=canonical,
            book="Joshua",
            chapter=1,
            verse=9,
            translation=translation,
        )

    service.search_service.get_verse = AsyncMock(side_effect=_get_verse)
    llm.chat = AsyncMock(return_value=LLMResponse(content=content, provider="test", model="m"))

    async def _stream(*args, **kwargs):
        for i in range(0, len(content), 7):
            yield content[i : i + 7]

    llm.chat_stream = _stream
    request = ChatRequest(message="위로해 주세요", language="ko")
    # The daily-count write fails (missing table): the answer must be unaffected.
    session = MagicMock()
    session.execute = AsyncMock(side_effect=RuntimeError("relation does not exist"))
    factory = MagicMock()
    factory.return_value.__aenter__ = AsyncMock(return_value=session)
    factory.return_value.__aexit__ = AsyncMock(return_value=False)
    with (
        patch("chat.service.resolve_translation", return_value=translation),
        patch("chat.service.verse_grounding_loose_mismatches_counter") as loose,
        patch("scripture.database.async_session_factory", factory),
    ):
        if stream:
            chunks = [c async for c in service.chat_stream(request)]
            completion = next(
                c for c in chunks if isinstance(c, dict) and c.get("type") == "completion"
            )
            assert "corrected_message" not in completion
            assert "corrections" not in completion
            assert completion["verses_cited"] == ["Joshua 1:9"]
        else:
            response = await service.chat(request)
            assert response.message == content
        await asyncio.gather(*loose_mismatches._PENDING)
    session.execute.assert_awaited_once()
    service.search_service.get_verse.assert_awaited()
    loose.add.assert_called_once_with(
        1, {"language": "ko", "reason": "fabricated", "book": "Joshua"}
    )


@pytest.mark.asyncio
@patch("chat.service.detect_language", return_value="en")
@patch("chat.service.get_translation_info", return_value=None)
@patch("chat.service.is_verse_lookup_request", return_value=False)
@patch("chat.service.extract_references", return_value=([], None))
async def test_detect_only_paraphrase_is_not_sent_to_the_client(
    mock_extract, mock_is_verse, mock_info, mock_detect
):
    """A detection that changes no text stays out of the stream completion."""
    canonical = (
        "For God so loved the world, that he gave his only Son, "
        "that whoever believes in him should not perish, but have eternal life."
    )
    content = (
        "John 3:16 teaches that God loved the world so much he gave his only Son, "
        "so whoever believes should not perish but have eternal life."
    )
    service, llm, _ = _make_chat_service()
    service.search_service = AsyncMock()
    empty = SearchResults(query="t", verses=[], passages=[])
    service.search_service.search = AsyncMock(return_value=empty)
    service.search_service.search_hybrid = AsyncMock(return_value=empty)
    service.search_service.get_verse = AsyncMock(
        return_value=VerseResult(
            reference="John 3:16",
            text=canonical,
            book="John",
            chapter=3,
            verse=16,
            translation="web",
        )
    )

    async def _stream(*args, **kwargs):
        yield content

    llm.chat_stream = _stream
    with (
        patch("chat.service.settings.grounding_paraphrases_mode", "detect"),
        patch("chat.service.verse_grounding_paraphrase_detections_counter") as paraphrased,
    ):
        request = ChatRequest(message="Tell me about John 3:16", language="en")
        chunks = [c async for c in service.chat_stream(request)]
    completion = next(c for c in chunks if isinstance(c, dict) and c.get("type") == "completion")
    paraphrased.add.assert_called_once()
    assert "corrected_message" not in completion
    assert "corrections" not in completion
