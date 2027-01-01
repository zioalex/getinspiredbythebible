"""
Scripture API routes - Bible data and search endpoints.
"""

import re
import time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel

from config import settings
from providers import EmbeddingProviderDep
from scripture import (
    DbSession,
    ScriptureRepository,
    ScriptureSearchService,
    SearchResults,
    VerseResult,
)
from utils.book_names import LOCALIZED_TO_ENGLISH, get_localized_book_name, normalize_book_name
from utils.language import get_all_translations, get_translation_info, resolve_translation
from utils.logging_config import get_logger
from utils.metrics import (
    scripture_fetch_errors_counter,
    scripture_search_counter,
    scripture_verses_returned,
)
from utils.open_paid_calls import PaidCallCheck, open_paid_call_check
from utils.security import require_ip_rate_limit

logger = get_logger("routes.scripture")
router = APIRouter(prefix="/scripture", tags=["scripture"])


# Verse text that is empty or only punctuation/whitespace/underscores (e.g. "////",
# "----", "...") is a data defect, never real scripture. re.UNICODE keeps real
# letters (Cyrillic/Greek/Arabic/CJK/Devanagari/Hangul are \w) from being treated
# as placeholders, so the guard is safe across every supported language.
_PLACEHOLDER_TEXT_RE = re.compile(r"^[\s\W_]*$", re.UNICODE)


def _is_placeholder(text: str | None) -> bool:
    """True if verse text is empty or consists only of punctuation/whitespace."""
    if text is None:
        return True
    return bool(_PLACEHOLDER_TEXT_RE.match(text))


class BooksResponse(BaseModel):
    """List of all Bible books."""

    books: list[dict]


class ChapterResponse(BaseModel):
    """Verses in a chapter."""

    book: str
    localized_book: str
    chapter: int
    verses: list[dict]
    translation: str | None = None
    translation_name: str | None = None


# ==================== Translations ====================


@router.get("/translations")
async def get_translations():
    """Get all available Bible translations."""
    return {"translations": get_all_translations()}


# ==================== Book Names ====================


@router.get("/book-names")
async def get_book_names(response: Response):
    """Return complete localized→English book name mapping for client-side verse detection."""
    multi_word_names = sorted(
        [key for key in LOCALIZED_TO_ENGLISH if " " in key and not key[0].isdigit()],
        key=len,
        reverse=True,
    )
    response.headers["Cache-Control"] = "public, max-age=86400"
    return {
        "localized_to_english": LOCALIZED_TO_ENGLISH,
        "multi_word_names": multi_word_names,
    }


# ==================== Books ====================


@router.get("/books", response_model=BooksResponse)
async def get_books(db: DbSession):
    """Get all Bible books in order."""
    repo = ScriptureRepository(db)
    books = await repo.get_all_books()

    return BooksResponse(
        books=[
            {
                "id": b.id,
                "name": b.name,
                "abbreviation": b.abbreviation,
                "testament": b.testament,
                "position": b.position,
            }
            for b in books
        ]
    )


# ==================== Verses ====================


@router.get("/verse/{book}/{chapter}/{verse}", response_model=VerseResult)
async def get_verse(
    book: str,
    chapter: int,
    verse: int,
    db: DbSession,
    embedding: EmbeddingProviderDep,
    translation: str | None = Query(None, description="Translation code (e.g., 'kjv', 'ita1927')"),
):
    """Get a specific verse by reference, optionally filtered by translation."""
    book = normalize_book_name(book)
    repo = ScriptureRepository(db)
    try:
        result = await repo.get_verse(book, chapter, verse, translation=translation)
    except TimeoutError:
        scripture_fetch_errors_counter.add(1, {"reason": "timeout", "endpoint": "verse"})
        logger.error(
            "verse_query_timeout",
            extra={"book": book, "chapter": chapter, "verse": verse, "translation": translation},
        )
        raise HTTPException(status_code=504, detail="Verse lookup timed out. Please try again.")
    except Exception:
        scripture_fetch_errors_counter.add(1, {"reason": "db_error", "endpoint": "verse"})
        logger.exception(
            "verse_query_db_error", extra={"book": book, "chapter": chapter, "verse": verse}
        )
        raise HTTPException(status_code=500, detail="Failed to load verse.")

    if not result:
        raise HTTPException(status_code=404, detail=f"Verse not found: {book} {chapter}:{verse}")

    if _is_placeholder(result.text):
        scripture_fetch_errors_counter.add(1, {"reason": "empty_text", "endpoint": "verse"})
        logger.warning(
            "verse_placeholder_text",
            extra={"reference": result.reference, "translation": result.translation},
        )
        raise HTTPException(
            status_code=502,
            detail=f"Verse data is unavailable for {book} {chapter}:{verse}.",
        )

    localized_book = get_localized_book_name(result.book.name, result.translation)
    return {
        "reference": result.reference,
        "text": result.text,
        "book": result.book.name,
        "localized_book": localized_book,
        "chapter": result.chapter_number,
        "verse": result.verse_number,
        "translation": result.translation,
    }


@router.get("/chapter/{book}/{chapter}", response_model=ChapterResponse)
async def get_chapter(
    book: str,
    chapter: int,
    db: DbSession,
    translation: str | None = Query(None, description="Translation code (e.g., 'kjv', 'ita1927')"),
    lang: Annotated[
        str | None,
        Query(description="UI language code (e.g. 'de') used to pick a default translation"),
    ] = None,
    http_request: Request = None,
):
    """Get all verses in a chapter, optionally filtered by translation."""
    book = normalize_book_name(book)
    repo = ScriptureRepository(db)
    try:
        verses = await repo.get_chapter_verses(book, chapter, translation=translation)
    except TimeoutError:
        scripture_fetch_errors_counter.add(1, {"reason": "timeout", "endpoint": "chapter"})
        logger.error(
            "chapter_query_timeout",
            extra={"book": book, "chapter": chapter, "translation": translation},
        )
        raise HTTPException(status_code=504, detail="Chapter lookup timed out. Please try again.")
    except Exception:
        scripture_fetch_errors_counter.add(1, {"reason": "db_error", "endpoint": "chapter"})
        logger.exception("chapter_query_db_error", extra={"book": book, "chapter": chapter})
        raise HTTPException(status_code=500, detail="Failed to load chapter.")

    if not verses:
        raise HTTPException(status_code=404, detail=f"Chapter not found: {book} {chapter}")

    # Drop placeholder/empty verses (bad source data, e.g. ITA1927 "////") — never
    # serve blank verse text. If the whole chapter is placeholders treat as missing.
    verses = [v for v in verses if not _is_placeholder(v.text)]
    if not verses:
        scripture_fetch_errors_counter.add(1, {"reason": "empty_text", "endpoint": "chapter"})
        logger.warning(
            "chapter_all_placeholder",
            extra={"book": book, "chapter": chapter, "translation": translation},
        )
        raise HTTPException(status_code=502, detail=f"Chapter data unavailable: {book} {chapter}.")

    # When no translation was requested, restrict to a single translation chosen
    # deterministically. The query returns every translation in the DB for this
    # chapter, so picking verses[0] would be non-deterministic and surface a
    # random version (any language) on each request. Prefer the caller's UI
    # language (`lang`) — the language they're actually reading — then fall back
    # to the Accept-Language header, then to the first translation by code so the
    # result is always stable.
    if not translation:
        available = {v.translation for v in verses}
        accept_lang = http_request.headers.get("accept-language", "") if http_request else ""
        header_lang = accept_lang.split(",")[0] if accept_lang else None
        language = (lang or header_lang or "").split("-")[0] or None
        preferred = resolve_translation(None, language)
        default_translation = preferred if preferred in available else sorted(available)[0]
        verses = [v for v in verses if v.translation == default_translation]

    # Get the translation from the first verse if not specified
    actual_translation = translation or (verses[0].translation if verses else None)
    trans_info = get_translation_info(actual_translation) if actual_translation else None

    # Localize book name for chapter response
    localized_book = get_localized_book_name(book, actual_translation)
    return ChapterResponse(
        book=book,
        localized_book=localized_book,
        chapter=chapter,
        verses=[
            {
                "reference": v.reference,
                "text": v.text,
                "book": v.book.name,
                "localized_book": get_localized_book_name(v.book.name, v.translation),
                "chapter": v.chapter_number,
                "verse": v.verse_number,
                "translation": v.translation,
            }
            for v in verses
        ],
        translation=actual_translation,
        translation_name=trans_info["name"] if trans_info else None,
    )


@router.get("/range/{book}/{chapter}/{start_verse}/{end_verse}")
async def get_verse_range(
    book: str,
    chapter: int,
    start_verse: int,
    end_verse: int,
    db: DbSession,
    embedding: EmbeddingProviderDep,
    translation: Annotated[
        str | None, Query(description="Translation code (e.g., 'kjv', 'ita1927')")
    ] = None,
):
    """Get a range of verses (e.g., John 3:16-21), optionally filtered by translation.

    Without ``translation`` the verses of every loaded translation are returned.
    """
    book = normalize_book_name(book)
    service = ScriptureSearchService(db, embedding)
    verses = await service.get_verse_range(
        book, chapter, start_verse, end_verse, translation=translation
    )

    if not verses:
        raise HTTPException(
            status_code=404, detail=f"Verses not found: {book} {chapter}:{start_verse}-{end_verse}"
        )

    return {"verses": verses}


# ==================== Search ====================


_search_rate_limit = require_ip_rate_limit("search", lambda: settings.rate_limit_search_per_minute)


@router.get("/search", response_model=SearchResults, dependencies=[Depends(_search_rate_limit)])
async def search_scripture(
    db: DbSession,
    embedding: EmbeddingProviderDep,
    may_embed: Annotated[PaidCallCheck, Depends(open_paid_call_check("search"))],
    q: str = Query(..., min_length=2, max_length=200, description="Search query"),
    max_verses: int = Query(5, ge=1, le=20),
    max_passages: int = Query(2, ge=0, le=5),
    translation: str | None = Query(None, description="Translation code (e.g., 'kjv', 'ita1927')"),
):
    """
    Semantic search for relevant scripture.

    Search using natural language queries like:
    - "I'm feeling anxious about my future"
    - "verses about forgiveness"
    - "comfort for grief"

    Optionally filter by translation code.

    Above the total ceiling on paid calls (BITB-482) this answers with a plain text search in the
    same translation instead: no passages and no ``similarity``.
    """
    service = ScriptureSearchService(db, embedding)

    if await may_embed():
        results = await service.search(
            query=q, max_verses=max_verses, max_passages=max_passages, translation=translation
        )
    else:
        verses = await service.text_search(q, max_verses, translation)
        results = SearchResults(query=q, verses=verses, passages=[])

    # Record search metrics
    scripture_search_counter.add(1)
    scripture_verses_returned.record(len(results.verses))

    return results


@router.get("/search/text", dependencies=[Depends(_search_rate_limit)])
async def search_text(
    db: DbSession,
    embedding: EmbeddingProviderDep,
    q: str = Query(..., min_length=2, max_length=200, description="Text to search"),
    limit: int = Query(20, ge=1, le=100),
):
    """
    Simple text search in verse content.

    Searches for exact text matches (case-insensitive).
    """
    service = ScriptureSearchService(db, embedding)
    verses = await service.text_search(q, limit)

    return {"query": q, "verses": verses}


# ==================== Stats ====================


_STATS_TTL_SECONDS = 300.0
_stats_cache: tuple[float, dict] | None = None


def reset_stats_cache() -> None:
    """Test hook: drop the cached /scripture/stats payload."""
    global _stats_cache
    _stats_cache = None


@router.get("/stats")
async def get_stats(db: DbSession):
    """Get database statistics (cached in-process for 5 minutes, BITB-298)."""
    global _stats_cache
    now = time.monotonic()
    if _stats_cache is not None and now - _stats_cache[0] < _STATS_TTL_SECONDS:
        return _stats_cache[1]
    repo = ScriptureRepository(db)
    stats = await repo.get_stats()
    _stats_cache = (now, stats)
    return stats
