"""BITB-267 — a verse reference directly after markdown bold (``**John 3:16**``), a dash or an
inverted mark is detected, given a span (text = the reference only, never the asterisks) and
resolved + corrected by grounding, in all 11 languages and for both KJV and WEB text."""

from unittest.mock import AsyncMock, patch

import pytest

from chat.service import ChatRequest
from providers import LLMResponse
from scripture.search import SearchResults, VerseResult
from tests.test_chat_coverage import _make_chat_service
from utils.verse_parser import extract_all_references, extract_citation_spans

# (language, reference as the model writes it, expected canonical book, chapter, verse)
CASES = [
    ("en", "John 3:16", "John", 3, 16),
    ("it", "Giovanni 3:16", "John", 3, 16),
    ("de", "Johannes 3,16", "John", 3, 16),
    ("es", "Juan 3:16", "John", 3, 16),
    ("fr", "Jean 3,16", "John", 3, 16),
    ("pt", "João 3:16", "John", 3, 16),
    ("ar", "يوحنا 3:16", "John", 3, 16),
    ("ru", "Иоанна 3:16", "John", 3, 16),
    ("zh", "约翰福音3:16", "John", 3, 16),
    ("hi", "यूहन्ना 3:16", "John", 3, 16),
    ("ko", "요한복음 3:16", "John", 3, 16),
]
WRAPS = ["**{}**", "***{}***", "**({})**", "**{}**,", "**[{}]**", "**（{}）**", "—{}", "¿{}?"]


@pytest.mark.parametrize("wrap", WRAPS)
@pytest.mark.parametrize("lang,ref,book,chapter,verse", CASES, ids=[c[0] for c in CASES])
def test_bold_wrapped_reference_detected_with_clean_span(wrap, lang, ref, book, chapter, verse):
    text = "Léelo: " + wrap.format(ref) + " hoy."
    refs = extract_all_references(text)
    assert [(r.book, r.chapter, r.verse_start) for r in refs] == [(book, chapter, verse)]
    spans = extract_citation_spans(text)
    assert len(spans) == 1
    s = spans[0]
    assert s.text == ref and "*" not in s.text
    assert text[s.start : s.end] == ref  # all test strings are BMP: UTF-16 == code points
    assert (s.start, s.end, s.occurrence) == (text.index(ref), text.index(ref) + len(ref), 0)
    assert (s.book, s.chapter, s.verse) == (book, chapter, verse)


@pytest.mark.parametrize(
    "text,ref",
    [
        ("**1 John 1:9**", "1 John 1:9"),
        ("**2 Corinthians 5:17**", "2 Corinthians 5:17"),
        ("**John 3:16-18**", "John 3:16-18"),
        ("**Johannes 3,16**", "Johannes 3,16"),
    ],
)
def test_bold_numbered_books_and_ranges(text, ref):
    spans = extract_citation_spans(text)
    assert [s.text for s in spans] == [ref]


def test_bold_numbered_book_is_not_split():
    (r,) = extract_all_references("**1 John 1:9**")
    assert r.book == "1 John"


def test_occurrence_counts_bold_and_plain_copies_together():
    text = "**John 3:16** and again John 3:16."
    assert [(s.text, s.occurrence) for s in extract_citation_spans(text)] == [
        ("John 3:16", 0),
        ("John 3:16", 1),
    ]


@pytest.mark.parametrize("text", ["abcJohn 3:16", "_John 3:16", "3John 3:16", "x*abcJohn 3:16"])
def test_letter_digit_underscore_glued_starts_stay_rejected(text):
    assert extract_all_references(text) == []
    assert extract_citation_spans(text) == []


KJV = "For God so loved the world, that he gave his only begotten Son."
WEB = "For God so loved the world, that he gave his one and only Son."


@pytest.mark.asyncio
@pytest.mark.parametrize("canonical,translation", [(KJV, "kjv"), (WEB, "web")])
@pytest.mark.parametrize(
    "content",
    [
        '**John 3:16**: "God loved the planet so much he sent his one child." Peace.',
        '"God loved the planet so much he sent his one child." (**John 3:16**) Peace.',
    ],
    ids=["ref-first", "quote-first"],
)
@patch("chat.service.detect_language", return_value="en")
@patch("chat.service.get_translation_info", return_value=None)
@patch("chat.service.is_verse_lookup_request", return_value=False)
@patch("chat.service.extract_references", return_value=([], None))
async def test_chat_grounds_bold_wrapped_reference(
    mock_extract, mock_is_verse, mock_info, mock_detect, content, canonical, translation
):
    """A quote beside a bold reference is resolved from the DB for the user's translation,
    corrected to that translation's text, and the server span excludes the asterisks."""
    service, llm, _ = _make_chat_service()
    service.search_service = AsyncMock()
    _empty = SearchResults(query="t", verses=[], passages=[])
    service.search_service.search = AsyncMock(return_value=_empty)
    service.search_service.search_hybrid = AsyncMock(return_value=_empty)
    service.search_service.get_verse = AsyncMock(
        return_value=VerseResult(
            reference="John 3:16",
            text=canonical,
            book="John",
            chapter=3,
            verse=16,
            translation=translation,
        )
    )
    service.search_service.get_verse_range = AsyncMock(return_value=[])
    llm.chat = AsyncMock(
        return_value=LLMResponse(
            content=content,
            provider="test",
            model="m",
        )
    )
    with patch("chat.service.resolve_translation", return_value=translation):
        response = await service.chat(ChatRequest(message="comfort me"))

    assert service.search_service.get_verse.await_count >= 1
    assert canonical in response.message
    assert "planet so much" not in response.message
    spans = [s for s in extract_citation_spans(response.message) if s.text == "John 3:16"]
    assert spans and "*" not in spans[0].text
