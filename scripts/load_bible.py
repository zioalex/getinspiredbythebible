#!/usr/bin/env python3
"""
Load Bible data into the database - Multilingual version.

This script downloads and loads Bible translations (KJV, Italian, German, etc.)
into the PostgreSQL database.

Usage:
    python load_bible.py                    # Load KJV (default)
    python load_bible.py --translation kjv  # Load specific translation
    python load_bible.py --list             # List available translations
    python load_bible.py --all              # Load all translations
    python load_bible.py --ci               # Load only 1 Corinthians (for CI testing)
    python load_bible.py -t cuv --books "Revelation"   # Re-load only some books (upsert; BITB-516)
    python load_bible.py --status           # Show verse count and embedding coverage per translation

Environment Variables:
    DATABASE_URL              - PostgreSQL connection string
    EMBEDDING_DIMENSIONS      - Vector dimensions (default: 1024 for Ollama, use 1536 for Azure OpenAI)
    BIBLE_DOWNLOAD_CACHE_DIR  - Optional directory for freshly downloaded translation JSON. Only
                                used when the committed data/bible/translations/<code>.json source
                                file does not already exist. Lets containers bind-mount
                                data/bible/translations read-only while still allowing first-run
                                downloads (e.g. KJV) to land in a writable cache instead of failing
                                with a PermissionError. Unset preserves the historical bare-host
                                behavior of writing straight into data/bible/translations/.
"""

import argparse
import asyncio
import json
import os
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import httpx

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "api"))

from db_url import asyncpg_engine_args
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

# Import translation configurations
from translations import (
    DEUTEROCANONICAL_BOOK_NAMES,
    TRANSLATIONS,
    list_available_translations,
    map_book_name,
)

# Bible books metadata (standard English names)
BIBLE_BOOKS = [
    # Old Testament
    {"name": "Genesis", "abbr": "Gen", "testament": "old", "position": 1},
    {"name": "Exodus", "abbr": "Exod", "testament": "old", "position": 2},
    {"name": "Leviticus", "abbr": "Lev", "testament": "old", "position": 3},
    {"name": "Numbers", "abbr": "Num", "testament": "old", "position": 4},
    {"name": "Deuteronomy", "abbr": "Deut", "testament": "old", "position": 5},
    {"name": "Joshua", "abbr": "Josh", "testament": "old", "position": 6},
    {"name": "Judges", "abbr": "Judg", "testament": "old", "position": 7},
    {"name": "Ruth", "abbr": "Ruth", "testament": "old", "position": 8},
    {"name": "1 Samuel", "abbr": "1Sam", "testament": "old", "position": 9},
    {"name": "2 Samuel", "abbr": "2Sam", "testament": "old", "position": 10},
    {"name": "1 Kings", "abbr": "1Kgs", "testament": "old", "position": 11},
    {"name": "2 Kings", "abbr": "2Kgs", "testament": "old", "position": 12},
    {"name": "1 Chronicles", "abbr": "1Chr", "testament": "old", "position": 13},
    {"name": "2 Chronicles", "abbr": "2Chr", "testament": "old", "position": 14},
    {"name": "Ezra", "abbr": "Ezra", "testament": "old", "position": 15},
    {"name": "Nehemiah", "abbr": "Neh", "testament": "old", "position": 16},
    {"name": "Esther", "abbr": "Esth", "testament": "old", "position": 17},
    {"name": "Job", "abbr": "Job", "testament": "old", "position": 18},
    {"name": "Psalms", "abbr": "Ps", "testament": "old", "position": 19},
    {"name": "Proverbs", "abbr": "Prov", "testament": "old", "position": 20},
    {"name": "Ecclesiastes", "abbr": "Eccl", "testament": "old", "position": 21},
    {"name": "Song of Solomon", "abbr": "Song", "testament": "old", "position": 22},
    {"name": "Isaiah", "abbr": "Isa", "testament": "old", "position": 23},
    {"name": "Jeremiah", "abbr": "Jer", "testament": "old", "position": 24},
    {"name": "Lamentations", "abbr": "Lam", "testament": "old", "position": 25},
    {"name": "Ezekiel", "abbr": "Ezek", "testament": "old", "position": 26},
    {"name": "Daniel", "abbr": "Dan", "testament": "old", "position": 27},
    {"name": "Hosea", "abbr": "Hos", "testament": "old", "position": 28},
    {"name": "Joel", "abbr": "Joel", "testament": "old", "position": 29},
    {"name": "Amos", "abbr": "Amos", "testament": "old", "position": 30},
    {"name": "Obadiah", "abbr": "Obad", "testament": "old", "position": 31},
    {"name": "Jonah", "abbr": "Jonah", "testament": "old", "position": 32},
    {"name": "Micah", "abbr": "Mic", "testament": "old", "position": 33},
    {"name": "Nahum", "abbr": "Nah", "testament": "old", "position": 34},
    {"name": "Habakkuk", "abbr": "Hab", "testament": "old", "position": 35},
    {"name": "Zephaniah", "abbr": "Zeph", "testament": "old", "position": 36},
    {"name": "Haggai", "abbr": "Hag", "testament": "old", "position": 37},
    {"name": "Zechariah", "abbr": "Zech", "testament": "old", "position": 38},
    {"name": "Malachi", "abbr": "Mal", "testament": "old", "position": 39},
    # New Testament
    {"name": "Matthew", "abbr": "Matt", "testament": "new", "position": 40},
    {"name": "Mark", "abbr": "Mark", "testament": "new", "position": 41},
    {"name": "Luke", "abbr": "Luke", "testament": "new", "position": 42},
    {"name": "John", "abbr": "John", "testament": "new", "position": 43},
    {"name": "Acts", "abbr": "Acts", "testament": "new", "position": 44},
    {"name": "Romans", "abbr": "Rom", "testament": "new", "position": 45},
    {"name": "1 Corinthians", "abbr": "1Cor", "testament": "new", "position": 46},
    {"name": "2 Corinthians", "abbr": "2Cor", "testament": "new", "position": 47},
    {"name": "Galatians", "abbr": "Gal", "testament": "new", "position": 48},
    {"name": "Ephesians", "abbr": "Eph", "testament": "new", "position": 49},
    {"name": "Philippians", "abbr": "Phil", "testament": "new", "position": 50},
    {"name": "Colossians", "abbr": "Col", "testament": "new", "position": 51},
    {"name": "1 Thessalonians", "abbr": "1Thess", "testament": "new", "position": 52},
    {"name": "2 Thessalonians", "abbr": "2Thess", "testament": "new", "position": 53},
    {"name": "1 Timothy", "abbr": "1Tim", "testament": "new", "position": 54},
    {"name": "2 Timothy", "abbr": "2Tim", "testament": "new", "position": 55},
    {"name": "Titus", "abbr": "Titus", "testament": "new", "position": 56},
    {"name": "Philemon", "abbr": "Phlm", "testament": "new", "position": 57},
    {"name": "Hebrews", "abbr": "Heb", "testament": "new", "position": 58},
    {"name": "James", "abbr": "Jas", "testament": "new", "position": 59},
    {"name": "1 Peter", "abbr": "1Pet", "testament": "new", "position": 60},
    {"name": "2 Peter", "abbr": "2Pet", "testament": "new", "position": 61},
    {"name": "1 John", "abbr": "1John", "testament": "new", "position": 62},
    {"name": "2 John", "abbr": "2John", "testament": "new", "position": 63},
    {"name": "3 John", "abbr": "3John", "testament": "new", "position": 64},
    {"name": "Jude", "abbr": "Jude", "testament": "new", "position": 65},
    {"name": "Revelation", "abbr": "Rev", "testament": "new", "position": 66},
]

# Books to load in CI mode (minimal set for testing semantic search)
# 1 Corinthians contains the famous "love chapter" (chapter 13)
CI_MODE_BOOKS = ["1 Corinthians"]


# Standard chapter count per book (the Bible structure is constant across translations).
CHAPTER_COUNTS = {
    "Genesis": 50,
    "Exodus": 40,
    "Leviticus": 27,
    "Numbers": 36,
    "Deuteronomy": 34,
    "Joshua": 24,
    "Judges": 21,
    "Ruth": 4,
    "1 Samuel": 31,
    "2 Samuel": 24,
    "1 Kings": 22,
    "2 Kings": 25,
    "1 Chronicles": 29,
    "2 Chronicles": 36,
    "Ezra": 10,
    "Nehemiah": 13,
    "Esther": 10,
    "Job": 42,
    "Psalms": 150,
    "Proverbs": 31,
    "Ecclesiastes": 12,
    "Song of Solomon": 8,
    "Isaiah": 66,
    "Jeremiah": 52,
    "Lamentations": 5,
    "Ezekiel": 48,
    "Daniel": 12,
    "Hosea": 14,
    "Joel": 3,
    "Amos": 9,
    "Obadiah": 1,
    "Jonah": 4,
    "Micah": 7,
    "Nahum": 3,
    "Habakkuk": 3,
    "Zephaniah": 3,
    "Haggai": 2,
    "Zechariah": 14,
    "Malachi": 4,
    "Matthew": 28,
    "Mark": 16,
    "Luke": 24,
    "John": 21,
    "Acts": 28,
    "Romans": 16,
    "1 Corinthians": 16,
    "2 Corinthians": 13,
    "Galatians": 6,
    "Ephesians": 6,
    "Philippians": 4,
    "Colossians": 4,
    "1 Thessalonians": 5,
    "2 Thessalonians": 3,
    "1 Timothy": 6,
    "2 Timothy": 4,
    "Titus": 3,
    "Philemon": 1,
    "Hebrews": 13,
    "James": 5,
    "1 Peter": 5,
    "2 Peter": 3,
    "1 John": 5,
    "2 John": 1,
    "3 John": 1,
    "Jude": 1,
    "Revelation": 22,
}


# Translations whose versification legitimately has fewer chapters than CHAPTER_COUNTS (which
# follows the KJV). Schlachter 1951 uses Hebrew numbering: Malachi has 3 chapters and the KJV's
# chapter 4 is Malachi 3:19-24. Without this the chapter-level checks (BITB-516) would flag a
# translation that is complete. Add an entry only after confirming the source, never to hide a gap.
CHAPTER_ALLOWANCES: dict[str, dict[str, int]] = {
    "schlachter": {"Malachi": 3},
}


def expected_chapters(translation_code: str, book_name: str) -> int:
    """Chapters this translation is expected to have for a book."""
    allowed = CHAPTER_ALLOWANCES.get(translation_code, {}).get(book_name)
    return allowed if allowed is not None else CHAPTER_COUNTS.get(book_name, 1)


def parse_books_arg(value: str) -> list[str]:
    """Parse ``--books "Revelation,1 Corinthians"`` into canonical English book names.

    Matching is case-insensitive. Raises ValueError naming any unknown book so a typo
    cannot silently load nothing.
    """
    by_lower = {b["name"].lower(): b["name"] for b in BIBLE_BOOKS}
    names: list[str] = []
    unknown: list[str] = []
    for raw in value.split(","):
        raw = raw.strip()
        if not raw:
            continue
        canonical = by_lower.get(raw.lower())
        if canonical is None:
            unknown.append(raw)
        elif canonical not in names:
            names.append(canonical)
    if unknown:
        raise ValueError(f"Unknown book(s): {', '.join(unknown)}")
    if not names:
        raise ValueError("--books needs at least one book name")
    return names


def log(message: str, flush: bool = True):
    """Print timestamped log message and flush immediately for CI visibility."""
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] {message}", flush=flush)


def resolve_bible_data_path(translation_code: str, primary_path: Path) -> Path:
    """Choose where to read/write a translation's Bible JSON.

    Precedence:
    1. `primary_path` (the committed `data/bible/translations/<code>.json` source) wins whenever
       it already exists on disk — this is the read-only source of truth, and the only place
       manual-only translations (e.g. Hindi, Luther) live, since they have no download URL.
    2. If it doesn't exist and `BIBLE_DOWNLOAD_CACHE_DIR` is set, downloads are written under
       `<BIBLE_DOWNLOAD_CACHE_DIR>/<translation_code>.json` instead. This lets containers bind
       `data/` read-only (so a UID mismatch between the container user and the host-owned bind
       mount can't produce a `PermissionError`) while still allowing a first-run download.
    3. Otherwise, fall back to `primary_path` — the historical bare-host default, where the
       process account owns `data/` and can write directly into it.

    This function never swallows permission errors itself; the caller's actual file write will
    raise normally if the resolved path turns out not to be writable.
    """
    if primary_path.exists():
        return primary_path

    cache_dir = os.environ.get("BIBLE_DOWNLOAD_CACHE_DIR")
    if cache_dir:
        return Path(cache_dir) / f"{translation_code}.json"

    return primary_path


async def download_translation(translation_code: str, output_path: Path) -> dict:
    """Download Bible translation JSON."""
    config = TRANSLATIONS[translation_code]

    if output_path.exists():
        log(f"📖 Loading {config['name']} from cache: {output_path}")
        with open(output_path, encoding="utf-8") as f:
            return json.load(f)

    # Guard: translations with no URL (e.g. manually-supplied data) cannot be downloaded
    if config.get("url") is None:
        log(
            f"⚠️  Skipping download for {config['name']} ({translation_code}): no source URL configured"
        )
        log(f"    This translation (source='{config['source']}') must be loaded manually.")
        return {}

    log(f"📥 Downloading {config['name']} ({config['language']}) from {config['source']}")
    log(f"    URL: {config['url']}")

    start_time = time.time()
    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.get(config["url"], follow_redirects=True)
        response.raise_for_status()
        data = response.json()

    elapsed = time.time() - start_time
    log(f"    Downloaded in {elapsed:.1f}s")

    # Save for future use
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    log(f"💾 Saved to: {output_path}")
    return data


def normalize_bible_data(data: dict | list, source: str) -> list:
    """
    Normalize different JSON formats to common structure.

    Returns: List of books with chapters containing verses
    Format: [{"name": "...", "chapters": [[v1, v2], [ch2...]]}, ...]
    """
    if source == "thiagobodruk":
        # Already in correct format: [{"abbrev": "gn", "chapters": [[v1, v2], ...]}]
        return data

    elif source == "getbible":
        # Format: {"books": [{"name": "...", "chapters": [{"verses": [{text, verse}, ...]}]}]}
        if isinstance(data, dict) and "books" in data:
            normalized = []
            for book in data.get("books", []):
                book_data = {"name": book.get("name", ""), "chapters": []}
                for chapter in book.get("chapters", []):
                    # Extract verse texts in order
                    verses = [v.get("text", "") for v in chapter.get("verses", [])]
                    book_data["chapters"].append(verses)
                normalized.append(book_data)
            return normalized

    # Fallback: return as-is
    return data if isinstance(data, list) else []


async def ensure_schema(session, embedding_dimensions: int = 1024):
    """Ensure database schema exists with translation support.

    Args:
        session: Database session
        embedding_dimensions: Vector dimensions (1024 for Ollama, 1536 for Azure OpenAI)
    """

    # Create translations table first
    await session.execute(text("""
        CREATE TABLE IF NOT EXISTS translations (
            code VARCHAR(20) PRIMARY KEY,
            name VARCHAR(100) NOT NULL,
            language VARCHAR(50) NOT NULL,
            language_code VARCHAR(10) NOT NULL,
            description TEXT,
            source_url TEXT,
            license VARCHAR(100) DEFAULT 'Public Domain',
            is_default BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """))

    # Create books, chapters, verses tables
    await session.execute(text("""
        CREATE TABLE IF NOT EXISTS books (
            id SERIAL PRIMARY KEY,
            name VARCHAR(50) NOT NULL UNIQUE,
            abbreviation VARCHAR(10) NOT NULL,
            testament VARCHAR(20) NOT NULL,
            position INTEGER NOT NULL
        )
    """))

    await session.execute(text("""
        CREATE TABLE IF NOT EXISTS chapters (
            id SERIAL PRIMARY KEY,
            book_id INTEGER REFERENCES books(id),
            number INTEGER NOT NULL,
            UNIQUE(book_id, number)
        )
    """))

    # Check if verses table needs translation column
    result = await session.execute(text("""
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'verses' AND column_name = 'translation'
    """))
    has_translation_column = result.fetchone() is not None

    if not has_translation_column:
        # Create new verses table with translation column
        await session.execute(text(f"""
            CREATE TABLE IF NOT EXISTS verses (
                id SERIAL PRIMARY KEY,
                book_id INTEGER REFERENCES books(id),
                chapter_id INTEGER REFERENCES chapters(id),
                chapter_number INTEGER NOT NULL,
                verse_number INTEGER NOT NULL,
                text TEXT NOT NULL,
                translation VARCHAR(20) DEFAULT 'kjv' NOT NULL REFERENCES translations(code),
                embedding vector({embedding_dimensions}),
                UNIQUE(book_id, chapter_number, verse_number, translation)
            )
        """))
    else:
        # Table exists with translation column - just ensure it exists
        await session.execute(text(f"""
            CREATE TABLE IF NOT EXISTS verses (
                id SERIAL PRIMARY KEY,
                book_id INTEGER REFERENCES books(id),
                chapter_id INTEGER REFERENCES chapters(id),
                chapter_number INTEGER NOT NULL,
                verse_number INTEGER NOT NULL,
                text TEXT NOT NULL,
                translation VARCHAR(20) DEFAULT 'kjv' NOT NULL REFERENCES translations(code),
                embedding vector({embedding_dimensions}),
                UNIQUE(book_id, chapter_number, verse_number, translation)
            )
        """))

    # Create other tables
    await session.execute(text(f"""
        CREATE TABLE IF NOT EXISTS passages (
            id SERIAL PRIMARY KEY,
            title VARCHAR(200) NOT NULL,
            start_book_id INTEGER NOT NULL REFERENCES books(id),
            start_chapter INTEGER NOT NULL,
            start_verse INTEGER NOT NULL,
            end_chapter INTEGER NOT NULL,
            end_verse INTEGER NOT NULL,
            text TEXT NOT NULL,
            topics VARCHAR(500),
            embedding vector({embedding_dimensions})
        )
    """))

    await session.execute(text(f"""
        CREATE TABLE IF NOT EXISTS topics (
            id SERIAL PRIMARY KEY,
            name VARCHAR(100) NOT NULL UNIQUE,
            description TEXT,
            parent_id INTEGER REFERENCES topics(id),
            embedding vector({embedding_dimensions})
        )
    """))

    # Create indexes
    await session.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_verse_embedding
        ON verses USING ivfflat (embedding vector_cosine_ops)
    """))

    await session.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_verses_translation
        ON verses(translation)
    """))

    await session.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_passage_embedding
        ON passages USING ivfflat (embedding vector_cosine_ops)
    """))

    await session.commit()


async def load_translation_metadata(session, translation_code: str):
    """Insert translation metadata into translations table."""
    config = TRANSLATIONS[translation_code]

    await session.execute(
        text("""
            INSERT INTO translations (code, name, language, language_code, description, is_default)
            VALUES (:code, :name, :language, :lang_code, :description, :is_default)
            ON CONFLICT (code) DO UPDATE
            SET name = :name, language = :language, description = :description
        """),
        {
            "code": config["code"],
            "name": config["name"],
            "language": config["language"],
            "lang_code": config["language_code"],
            "description": config.get("description"),
            "is_default": config.get("is_default", False),
        },
    )
    await session.commit()
    log(f"✅ Loaded translation metadata: {config['name']} ({config['code']})")


async def ensure_books_and_chapters(session) -> dict:
    """Ensure books and chapters exist in database. Returns book_ids mapping."""

    # Check if books already loaded
    result = await session.execute(text("SELECT COUNT(*) FROM books"))
    book_count = result.scalar()

    if book_count == 66:
        # Books already exist, fetch IDs
        log("📚 Books already loaded, fetching IDs...")
        result = await session.execute(text("SELECT id, name FROM books"))
        book_ids = {row[1]: row[0] for row in result.fetchall()}
        return book_ids

    log("📚 Loading books and chapters (one-time setup)...")

    # Insert books
    book_ids = {}
    for book_meta in BIBLE_BOOKS:
        result = await session.execute(
            text("""
                INSERT INTO books (name, abbreviation, testament, position)
                VALUES (:name, :abbr, :testament, :position)
                ON CONFLICT (name) DO UPDATE SET name = :name
                RETURNING id
            """),
            {
                "name": book_meta["name"],
                "abbr": book_meta["abbr"],
                "testament": book_meta["testament"],
                "position": book_meta["position"],
            },
        )
        book_ids[book_meta["name"]] = result.scalar_one()

    await session.commit()

    # Insert chapters for each book (Bible structure is constant)
    # We know chapter counts from standard Bible structure

    for book_name, book_id in book_ids.items():
        num_chapters = CHAPTER_COUNTS.get(book_name, 1)
        for chapter_num in range(1, num_chapters + 1):
            await session.execute(
                text("""
                    INSERT INTO chapters (book_id, number)
                    VALUES (:book_id, :number)
                    ON CONFLICT (book_id, number) DO NOTHING
                """),
                {"book_id": book_id, "number": chapter_num},
            )

    await session.commit()
    log(f"✅ Loaded {len(book_ids)} books with chapters")

    return book_ids


async def load_verses(session, translation_code: str, bible_data: list, books_filter: list = None):
    """Load verses for a specific translation.

    Uses per-book batch inserts (executemany) to minimise round-trips:
    one INSERT … VALUES call per book instead of one per verse.

    Args:
        session: Database session
        translation_code: Translation code (e.g., 'kjv')
        bible_data: Bible data from JSON
        books_filter: Optional list of book names to load (None = all books)
    """

    config = TRANSLATIONS[translation_code]
    book_name_map = config.get("book_names")

    # Get book IDs
    result = await session.execute(text("SELECT id, name FROM books ORDER BY position"))
    book_ids = {row[1]: row[0] for row in result.fetchall()}

    # Normalize data format
    normalized_data = normalize_bible_data(bible_data, config["source"])

    verse_count = 0
    loaded_books: set[str] = set()
    total_books = len(normalized_data)
    books_loaded = 0
    start_time = time.time()

    for book_idx, book_data in enumerate(normalized_data):
        # Get book name - handle both dict and list formats
        if isinstance(book_data, dict) and "name" in book_data:
            local_name = book_data["name"]
            chapters = book_data.get("chapters", [])
        else:
            # thiagobodruk format uses index
            local_name = BIBLE_BOOKS[book_idx]["name"]
            chapters = book_data.get("chapters", []) if isinstance(book_data, dict) else []

        # Map localized name to standard English name
        if book_name_map:
            standard_name = map_book_name(local_name, translation_code)
        else:
            standard_name = local_name

        book_id = book_ids.get(standard_name)
        if not book_id:
            if local_name in DEUTEROCANONICAL_BOOK_NAMES:
                log(f"  ℹ️  Skipping deuterocanonical book: {local_name}")
            else:
                log(f"  ⚠️ Unknown book: {local_name} -> {standard_name}")
            continue

        # Skip if not in filter (when filter is specified)
        if books_filter and standard_name not in books_filter:
            continue

        books_loaded += 1
        loaded_books.add(standard_name)
        book_verse_count = 0
        num_chapters = len(chapters)
        book_start = time.time()

        log(f"  📖 [{books_loaded}/{total_books}] {standard_name} ({num_chapters} chapters)...")

        # Get chapter IDs for this book
        chapter_result = await session.execute(
            text("SELECT id, number FROM chapters WHERE book_id = :book_id"), {"book_id": book_id}
        )
        chapter_ids = {row[1]: row[0] for row in chapter_result.fetchall()}

        # Accumulate all verse rows for this book then insert in a single executemany call.
        # This turns ~500 individual round-trips (for an average OT book) into one,
        # reducing the ~31 k per-translation round-trips to ~66 (one per book).
        batch = []
        for chapter_idx, chapter_verses in enumerate(chapters):
            chapter_num = chapter_idx + 1
            chapter_id = chapter_ids.get(chapter_num)

            if not chapter_id:
                continue

            for verse_idx, verse_text in enumerate(chapter_verses):
                verse_num = verse_idx + 1
                batch.append(
                    {
                        "book_id": book_id,
                        "chapter_id": chapter_id,
                        "chapter_num": chapter_num,
                        "verse_num": verse_num,
                        "text": verse_text,
                        "translation": translation_code,
                    }
                )

        try:
            if batch:
                await session.execute(
                    text("""
                        INSERT INTO verses
                            (book_id, chapter_id, chapter_number, verse_number, text, translation)
                        VALUES
                            (:book_id, :chapter_id, :chapter_num, :verse_num, :text, :translation)
                        ON CONFLICT (book_id, chapter_number, verse_number, translation)
                        DO UPDATE SET text = :text
                    """),
                    batch,
                )
                book_verse_count = len(batch)
                verse_count += book_verse_count

            await session.commit()
            book_elapsed = time.time() - book_start
            log(f"      ✓ {standard_name}: {book_verse_count:,} verses in {book_elapsed:.1f}s")

        except Exception:
            log(f"  ❌ Error inserting verses for {standard_name} — rolling back and continuing")
            traceback.print_exc()
            await session.rollback()

    if not books_filter:
        missing = [b["name"] for b in BIBLE_BOOKS if b["name"] not in loaded_books]
        if missing:
            log(
                f"  ⚠️ {len(missing)} canonical book(s) were NOT loaded for {translation_code}: "
                f"{', '.join(missing)}. Run scripts/audit_translation_chapters.py (BITB-516)."
            )

    elapsed = time.time() - start_time
    log(f"  ⏱️  Completed in {elapsed:.1f}s ({verse_count:,} total verses)")

    return verse_count


async def find_unloaded_chapters(session, translation_code: str) -> dict[str, list[int]]:
    """Standard chapters with no verse rows for the translation (BITB-516), in Bible order.

    Compared against ``CHAPTER_COUNTS`` in Python rather than the ``chapters`` table, which
    is only populated after the already-loaded check runs on a fresh database.
    """
    result = await session.execute(
        text("""
            SELECT DISTINCT b.name, v.chapter_number
            FROM verses v JOIN books b ON b.id = v.book_id
            WHERE v.translation = :code
            """),
        {"code": translation_code},
    )
    present = {(row[0], row[1]) for row in result.fetchall()}
    missing: dict[str, list[int]] = {}
    for meta in BIBLE_BOOKS:
        name = meta["name"]
        absent = [
            n
            for n in range(1, expected_chapters(translation_code, name) + 1)
            if (name, n) not in present
        ]
        if absent:
            missing[name] = absent
    return missing


def describe_chapter_gaps(missing: dict[str, list[int]], translation_code: str = "") -> str:
    """ "Revelation (all 22 chapters), Lamentations 3" style summary of a gap dict."""
    parts = []
    for name, chapters in missing.items():
        if len(chapters) == expected_chapters(translation_code, name):
            parts.append(f"{name} (all {len(chapters)} chapters)")
        else:
            parts.append(f"{name} {', '.join(map(str, chapters))}")
    return "; ".join(parts)


async def check_translation_loaded(session, translation_code: str) -> tuple[bool, int]:
    """Check if a translation is already fully loaded in the database.

    "Fully" means a verse in every one of the 1,189 standard chapters. This replaced a
    ``>= 30,000 verses`` floor (BITB-516): cuv and krv were loaded with a whole book skipped,
    the count still cleared the floor, and they were then skipped as "already loaded" forever.
    A chapter-level test needs no magic number and also catches a single missing chapter.

    Returns:
        Tuple of (is_loaded, verse_count)
    """
    try:
        result = await session.execute(
            text("SELECT COUNT(*) FROM verses WHERE translation = :code"),
            {"code": translation_code},
        )
        count = result.scalar() or 0
        missing = await find_unloaded_chapters(session, translation_code)
        if missing and count:
            log(
                f"⚠️  {translation_code} has {count:,} verses but is missing: "
                f"{describe_chapter_gaps(missing, translation_code)}"
            )
        return not missing, count
    except Exception:
        return False, 0


async def print_status_report(database_url: str) -> None:
    """Query the DB and print a status table showing verse/embedding coverage per translation."""
    try:
        db_url, connect_args = asyncpg_engine_args(database_url)
        engine = create_async_engine(db_url, connect_args=connect_args)
        async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        async with async_session() as session:
            result = await session.execute(text("""
                    SELECT
                        t.code,
                        t.name,
                        t.language,
                        t.language_code,
                        COALESCE(v.verse_count, 0)    AS verse_count,
                        COALESCE(v.embedded_count, 0) AS embedded_count
                    FROM translations t
                    LEFT JOIN (
                        SELECT
                            translation,
                            COUNT(*)         AS verse_count,
                            COUNT(embedding) AS embedded_count
                        FROM verses
                        GROUP BY translation
                    ) v ON t.code = v.translation
                    ORDER BY t.language_code, t.code
                """))
            rows = result.fetchall()

        await engine.dispose()

        log("=" * 72)
        log("TRANSLATION STATUS REPORT")
        log("=" * 72)
        log(f"{'Code':<14} {'Name':<28} {'Lang':<5} {'Verses':>8} {'Embedded':>9}  Status")
        log("-" * 72)

        not_loaded: list[str] = []
        no_embeds: list[str] = []
        partial: list[str] = []
        ready: list[str] = []

        for code, name, _language, lang_code, verse_count, embedded_count in rows:
            if verse_count == 0:
                status = "❌ NOT LOADED"
                not_loaded.append(code)
            elif verse_count < 30_000:
                status = f"⚠️  PARTIAL ({verse_count:,})"
                partial.append(code)
            elif embedded_count == 0:
                status = "⚠️  NO EMBEDDINGS"
                no_embeds.append(code)
            elif embedded_count < verse_count * 0.95:
                pct = embedded_count / verse_count * 100
                status = f"⚠️  {pct:.0f}% embedded"
                no_embeds.append(code)
            else:
                status = "✅ READY"
                ready.append(code)
            log(
                f"{code:<14} {name:<28} {lang_code:<5}"
                f" {verse_count:>8,} {embedded_count:>9,}  {status}"
            )

        log("=" * 72)
        log(
            f"Summary: {len(ready)} ready  |  {len(not_loaded)} not loaded  |"
            f"  {len(no_embeds)} missing embeddings  |  {len(partial)} partial"
        )
        if not_loaded:
            log("\nTo load missing verse data:")
            for code in not_loaded:
                log(f"  python load_bible.py --translation {code}")
        if no_embeds:
            log("\nTo generate missing embeddings:")
            for code in no_embeds:
                log(f"  python create_embeddings.py --translation {code}")
        if partial:
            log("\nPartial loads (re-run to complete or use --force):")
            for code in partial:
                log(f"  python load_bible.py --translation {code} --force")

    except Exception:
        log("❌ Could not connect to database — check DATABASE_URL")
        log(traceback.format_exc())


async def load_translation_to_db(
    database_url: str,
    translation_code: str,
    embedding_dimensions: int = 1024,
    books_filter: list = None,
    force: bool = False,
):
    """Load a specific Bible translation into the database.

    Args:
        database_url: PostgreSQL connection string
        translation_code: Translation code (e.g., 'kjv', 'ita1927')
        embedding_dimensions: Vector dimensions (1024 for Ollama, 1536 for Azure OpenAI)
        books_filter: Optional list of book names to load (None = all books)
        force: Force reload even if translation already exists
    """

    try:
        database_url, connect_args = asyncpg_engine_args(database_url)

        engine = create_async_engine(database_url, connect_args=connect_args)
        async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        async with engine.begin() as conn:
            # Create vector extension
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

        async with async_session() as session:
            # Ensure schema exists with correct embedding dimensions
            await ensure_schema(session, embedding_dimensions)

            # Check if translation is already loaded (skip check in CI mode with filter)
            if not force and not books_filter:
                is_loaded, existing_count = await check_translation_loaded(
                    session, translation_code
                )
                if is_loaded:
                    log(
                        f"⏭️  Skipping {TRANSLATIONS[translation_code]['name']} - already loaded ({existing_count:,} verses)"
                    )
                    await engine.dispose()
                    return

            # Load translation metadata
            await load_translation_metadata(session, translation_code)

            # Ensure books and chapters exist
            book_ids = await ensure_books_and_chapters(session)

            # Download translation data. Prefer the committed source file; fall back to
            # BIBLE_DOWNLOAD_CACHE_DIR (if configured) when it's missing and needs downloading.
            primary_bible_path = (
                Path(__file__).parent.parent
                / "data"
                / "bible"
                / "translations"
                / f"{translation_code}.json"
            )
            bible_path = resolve_bible_data_path(translation_code, primary_bible_path)
            bible_data = await download_translation(translation_code, bible_path)

            # Skip verse loading if no data available (e.g. manual-only translations with no URL)
            if not bible_data:
                log(
                    f"⏭️  No verse data available for {translation_code} — metadata registered but no verses loaded."
                )
                await engine.dispose()
                return

            # Load verses
            if books_filter:
                log(
                    f"📝 Loading verses for {TRANSLATIONS[translation_code]['name']} (filtered: {', '.join(books_filter)})..."
                )
            else:
                log(f"📝 Loading verses for {TRANSLATIONS[translation_code]['name']}...")
            verse_count = await load_verses(session, translation_code, bible_data, books_filter)

            log(f"✅ Loaded {verse_count:,} verses for {translation_code}")

            # A full load that leaves canonical books empty must fail loudly (BITB-516),
            # not pass with a log line nobody reads. The rows already inserted are kept.
            if not books_filter:
                missing = await find_unloaded_chapters(session, translation_code)
                if missing:
                    raise RuntimeError(
                        f"{translation_code}: no verses loaded for {describe_chapter_gaps(missing, translation_code)}. "
                        "Run scripts/audit_translation_chapters.py to find the cause."
                    )

        await engine.dispose()

    except Exception:
        log(f"❌ Fatal error loading translation '{translation_code}':")
        log(traceback.format_exc())
        raise


async def main():
    """Main entry point."""

    # Parse command-line arguments
    parser = argparse.ArgumentParser(description="Load Bible translations into database")
    parser.add_argument(
        "--translation",
        "-t",
        type=str,
        help="Translation code to load (kjv, ita1927, deu1912, web)",
    )
    parser.add_argument("--list", "-l", action="store_true", help="List available translations")
    parser.add_argument("--all", "-a", action="store_true", help="Load all translations")
    parser.add_argument(
        "--dimensions",
        "-d",
        type=int,
        help="Embedding dimensions (1024 for Ollama, 1536 for Azure OpenAI)",
    )
    parser.add_argument(
        "--ci",
        action="store_true",
        help="CI mode: load only 1 Corinthians (minimal data for testing semantic search)",
    )
    parser.add_argument(
        "--books",
        "-b",
        type=str,
        help=(
            "Comma-separated English book names to (re)load, e.g. "
            '"Revelation,Lamentations". Upserts only those books, skips the already-loaded '
            "check, and is combined with --translation. Not valid with --ci."
        ),
    )
    parser.add_argument(
        "--force",
        "-f",
        action="store_true",
        help="Force reload translations even if already loaded",
    )
    parser.add_argument(
        "--status",
        "-s",
        action="store_true",
        help="Show translation load status (verse counts and embedding coverage) then exit",
    )

    args = parser.parse_args()

    # Get database URL
    database_url = os.getenv(
        "DATABASE_URL",
        "postgresql://bible:bible123@localhost:5432/bibledb",  # pragma: allowlist secret
    )

    # Get embedding dimensions (CLI arg > env var > default)
    embedding_dimensions = args.dimensions or int(os.getenv("EMBEDDING_DIMENSIONS", "1024"))

    # List translations and exit
    if args.list:
        log("📚 Available translations:")
        for trans in list_available_translations():
            log(f"  - {trans['code']:<12} {trans['name']:<30} ({trans['language']})")
        return

    if args.status:
        await print_status_report(database_url)
        return

    # Determine which translations to load
    if args.all:
        translations_to_load = list(TRANSLATIONS.keys())
    elif args.translation:
        if args.translation not in TRANSLATIONS:
            log(f"❌ Unknown translation: {args.translation}")
            log(f"   Available: {', '.join(TRANSLATIONS.keys())}")
            return
        translations_to_load = [args.translation]
    else:
        # Default: load KJV
        translations_to_load = ["kjv"]

    # Determine books filter (CI mode loads only specific books)
    if args.books and args.ci:
        parser.error("--books cannot be combined with --ci")
    if args.books and not args.translation:
        parser.error("--books requires --translation")
    if args.books:
        try:
            books_filter = parse_books_arg(args.books)
        except ValueError as exc:
            parser.error(str(exc))
    else:
        books_filter = CI_MODE_BOOKS if args.ci else None

    # Load each translation
    total_translations = len(translations_to_load)
    log(f"🗄️  Database: {database_url}")
    log(f"📐 Embedding dimensions: {embedding_dimensions}")
    log(f"📖 Translations to load: {total_translations} ({', '.join(translations_to_load)})")
    if books_filter:
        log(f"📚 Filtered load: only {', '.join(books_filter)}")

    if args.force:
        log("⚠️  Force mode: will reload all translations even if they exist")

    if args.all:
        log("\n📊 Current state before loading:")
        await print_status_report(database_url)
        log("")

    overall_start = time.time()
    for idx, trans_code in enumerate(translations_to_load, 1):
        log(f"\n{'='*60}")
        log(
            f"[{idx}/{total_translations}] Loading: {TRANSLATIONS[trans_code]['name']} ({trans_code})"
        )
        log(f"{'='*60}")
        await load_translation_to_db(
            database_url, trans_code, embedding_dimensions, books_filter, args.force
        )

    overall_elapsed = time.time() - overall_start
    log(
        f"\n🎉 All {total_translations} translations loaded successfully in {overall_elapsed:.1f}s!"
    )
    log("\nNext step: Run create_embeddings.py to generate semantic search vectors")
    log("Example: python create_embeddings.py --translation ita1927")
    if embedding_dimensions == 1536:
        log("   (or create_azure_embeddings.py for Azure OpenAI)")


if __name__ == "__main__":
    asyncio.run(main())
