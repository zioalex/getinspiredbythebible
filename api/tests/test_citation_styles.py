"""BITB-509 — citation styles the parser used to miss.

Korean/Chinese `5장 3절` / `5章3节`, the variant book names (प्सल्म, 2코린토서, 2 Korinther,
فيلبي, Галатях), and vocalised Arabic references next to a quote. Web and Android are held to
the same styles by tests/fixtures/verse_reference_corpus.json.
"""

from unittest.mock import AsyncMock, patch

import pytest

from chat.service import ChatRequest
from chat.verse_grounding import ground_response
from providers import LLMResponse
from scripture.search import SearchResults, VerseResult
from tests.test_chat_coverage import _make_chat_service
from tests.test_verse_grounding import FakeVerse
from utils.verse_parser import (
    extract_all_references,
    extract_citation_spans,
    extract_inline_quotes,
)

NEW_STYLES = [
    ("로마서 5장 3절", "Romans 5:3"),
    ("로마서 5장 3-5절", "Romans 5:3-5"),
    ("로마서 12장 12절을 보세요", "Romans 12:12"),
    ("로마서5장3절", "Romans 5:3"),
    ("**로마서 5장 3절**", "Romans 5:3"),
    ("(로마서 5장 3절)", "Romans 5:3"),
    ("로마서 8:28절", "Romans 8:28"),
    ("2코린토서 7장 4절", "2 Corinthians 7:4"),
    ("1코린토서 13:4", "1 Corinthians 13:4"),
    ("प्सल्म 31:7", "Psalms 31:7"),
    ("罗马书 5章3节", "Romans 5:3"),
    ("罗马书5章3节", "Romans 5:3"),
    ("（罗马书 5章3-5节）", "Romans 5:3-5"),
    ("羅馬書 5章3節", "Romans 5:3"),
    ("2 Korinther 1,4", "2 Corinthians 1:4"),
    ("1 Mose 1:1", "Genesis 1:1"),
    ("5 Mose 6,5", "Deuteronomy 6:5"),
    ("1 Johannes 4,8", "1 John 4:8"),
    ("فيلبي 2:27", "Philippians 2:27"),
    ("В Галатях 5:22", "Galatians 5:22"),
]


@pytest.mark.parametrize("text,expected", NEW_STYLES)
def test_new_style_parses(text, expected):
    assert [str(r) for r in extract_all_references(text)] == [expected]


@pytest.mark.parametrize(
    "text",
    [
        "로마서 5장 3가지 이유",
        "로마서 5장 3번",
        "로마서 5장 3 절대",
        "로마서 5장에는 3절이 있습니다",
        "罗马书 5章3个要点",
        "罗马书第5章有3节",
    ],
)
def test_chapter_marker_without_verse_marker_is_not_a_citation(text):
    assert extract_all_references(text) == []


@pytest.mark.parametrize(
    "language,text,expected",
    [
        ("en", "(John 3:16)", "John 3:16"),
        ("it", "[Salmo 23:1]", "Psalms 23:1"),
        ("de", "Johannes 3,16", "John 3:16"),
        ("es", "Juan 3:16-18", "John 3:16-18"),
        ("fr", "Jean 3:16", "John 3:16"),
        ("pt", "João 3:16", "John 3:16"),
        ("ar", "يوحنا 3:16", "John 3:16"),
        ("ru", "Иоанна 3:16", "John 3:16"),
        ("zh", "《约翰福音》3：16", "John 3:16"),
        ("hi", "यूहन्ना ३:१६", "John 3:16"),
        ("ko", "「요한복음」3:16", "John 3:16"),
    ],
)
def test_existing_style_still_parses(language, text, expected):
    assert [str(r) for r in extract_all_references(text)] == [expected]


@pytest.mark.parametrize(
    "text",
    [
        "나아가 5장 3절을 보면",
        "더 나아가 12장 2절에서",
        "찾아가 3장 16절",
        "의미가 5장 3절",
        "필요나 2장 3절",
    ],
)
def test_book_name_is_not_read_inside_a_word(text):
    assert extract_all_references(text) == []
    assert extract_citation_spans(text) == []


@pytest.mark.parametrize("prose", ["나아가 5장 3절을 보면", "더 나아가 5:3 말씀은"])
def test_grounding_does_not_insert_song_of_songs_into_a_romans_answer(prose):
    answer = f'로마서 8:28: "{CANONICAL}" {prose} "{WRONG}"'
    verses = [
        FakeVerse("Romans", 8, 28, CANONICAL),
        FakeVerse("Song of Solomon", 5, 3, "내가 옷을 벗었으니 어찌 다시 입겠으며 발을 씻었으니"),
    ]
    grounded, corrections = ground_response(answer, verses, set(), language="ko")
    assert grounded == answer
    assert all(not c.reference.startswith("Song") for c in corrections)


@pytest.mark.parametrize("text", ["로마서 5장 3-5절", "罗马书 5章3节", "로마서 8:28절"])
def test_span_includes_the_verse_marker(text):
    (span,) = extract_citation_spans(f"{text}.")
    assert span.text == text


VOCALISED = "يُوحَنَّا 3:16"
AR_QUOTE = "هكذا أحب الله العالم حتى بذل ابنه الوحيد"


@pytest.mark.parametrize(
    "text",
    [
        f'{VOCALISED}: "{AR_QUOTE}"',
        f'{VOCALISED} يَقُولُ: "{AR_QUOTE}"',
        f'"{AR_QUOTE}" ({VOCALISED})',
    ],
)
def test_vocalised_arabic_reference_pairs_with_its_quote(text):
    (quote,) = extract_inline_quotes(text, "ar")
    assert str(quote.reference) == "John 3:16"
    assert quote.quoted_text == AR_QUOTE
    assert text[slice(*quote.span)] == AR_QUOTE
    assert text[slice(*quote.ref_span)] == VOCALISED


def test_long_vocalised_text_before_a_reference_keeps_offsets():
    text = f'{"قَالَ الرَّبُّ. " * 8}{VOCALISED}: "{AR_QUOTE}"'
    (quote,) = extract_inline_quotes(text, "ar")
    assert text[slice(*quote.ref_span)] == VOCALISED


# (language, translation, answer around the quote, book, chapter, verse)
END_TO_END = [
    ("ko", "korean", '로마서 5장 3절: "{}"', "Romans", 5, 3),
    ("zh", "cuv", "罗马书 5章3节说：“{}”", "Romans", 5, 3),
    ("hi", "hindi", 'प्सल्म 31:7: "{}"', "Psalms", 31, 7),
    ("de", "schlachter", '2 Korinther 1,4: "{}"', "2 Corinthians", 1, 4),
    ("ar", "arabicsv", 'فِيلبي 2:27: "{}"', "Philippians", 2, 27),
]
# A near-miss of the verse, which grounding rewrites to the text of the selected translation.
CANONICAL = "tribulation worketh patience and patience experience and experience hope"
WRONG = "tribulation brings endurance, endurance brings experience, and experience hope"


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [False, True], ids=["chat", "chat_stream"])
@pytest.mark.parametrize(
    "language,translation,answer,book,chapter,verse", END_TO_END, ids=[c[0] for c in END_TO_END]
)
@patch("chat.service.get_translation_info", return_value=None)
@patch("chat.service.is_verse_lookup_request", return_value=False)
@patch("chat.service.extract_references", return_value=([], None))
async def test_new_style_is_resolved_and_its_quote_grounded(
    mock_extract,
    mock_is_verse,
    mock_info,
    language,
    translation,
    answer,
    book,
    chapter,
    verse,
    stream,
):
    content = answer.format(WRONG)
    service, llm, _ = _make_chat_service()
    service.search_service = AsyncMock()
    empty = SearchResults(query="t", verses=[], passages=[])
    service.search_service.search = AsyncMock(return_value=empty)
    service.search_service.search_hybrid = AsyncMock(return_value=empty)

    async def _get_verse(b, c, v, requested=None, *a, **kw):
        assert (b, c, v, requested) == (book, chapter, verse, translation)
        return VerseResult(
            reference=f"{b} {c}:{v}",
            text=CANONICAL,
            book=b,
            chapter=c,
            verse=v,
            translation=translation,
        )

    service.search_service.get_verse = AsyncMock(side_effect=_get_verse)
    llm.chat = AsyncMock(return_value=LLMResponse(content=content, provider="test", model="m"))

    async def _stream(*args, **kwargs):
        for i in range(0, len(content), 7):
            yield content[i : i + 7]

    llm.chat_stream = _stream
    request = ChatRequest(message="help", language=language)
    with (
        patch("chat.service.detect_language", return_value=language),
        patch("chat.service.resolve_translation", return_value=translation),
    ):
        if stream:
            chunks = [c async for c in service.chat_stream(request)]
            completion = next(
                c for c in chunks if isinstance(c, dict) and c.get("type") == "completion"
            )
            final = completion["corrected_message"]
            assert completion["verses_cited"] == [f"{book} {chapter}:{verse}"]
        else:
            final = (await service.chat(request)).message
    assert CANONICAL in final
    assert WRONG not in final
    assert final == content.replace(WRONG, CANONICAL)


@pytest.mark.parametrize(
    "prose,book,chapter,verse",
    [("의미가 5장 3절", "Micah", 5, 3), ("필요나 2장 3절", "Jonah", 2, 3)],
)
def test_grounding_does_not_insert_a_book_read_from_a_word_ending(prose, book, chapter, verse):
    answer = f'{prose} "{WRONG}"'
    grounded, corrections = ground_response(
        answer, [FakeVerse(book, chapter, verse, CANONICAL)], set(), language="ko"
    )
    assert grounded == answer
    assert corrections == []


@pytest.mark.parametrize(
    "text,expected",
    [
        ("## 로마서 5장\n\n3절:", []),
        ("로마서 5장 3\n- 5절", []),
        ("### 요한복음 3:16\n\n- 17절은", ["John 3:16"]),
        ("John 3:16 ~ 5 minutes", ["John 3:16"]),
        ("John 3:16~18", ["John 3:16-18"]),
        ("로마서 5:3 ~ 5절", ["Romans 5:3-5"]),
    ],
)
def test_citation_does_not_cross_lines_or_read_a_spaced_tilde(text, expected):
    assert [str(r) for r in extract_all_references(text)] == expected
    assert all("\n" not in span.text for span in extract_citation_spans(text))
