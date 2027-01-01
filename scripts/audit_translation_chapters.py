#!/usr/bin/env python3
"""Audit a translation's chapter coverage (BITB-516) and embedding coverage (BITB-519).

The chapter endpoint answers 404 when a (book, chapter, translation) has no rows, and topic
pages throw on that. This finds the gaps, either in the source JSON that
``scripts/load_bible.py`` loads or in the database that was loaded from it, so the cause can
be told apart:

* a book the source has but the loader could not map (``unmapped source books``),
* a book the source does not have at all (``missing books``),
* a chapter the source has with no verse text (``empty chapters``), or absent (``missing chapters``),
* a source that has the data while the DB does not (compare the two modes).

Usage:
    python scripts/audit_translation_chapters.py --translation cuv                # committed/cached JSON
    python scripts/audit_translation_chapters.py --translation krv --file krv.json
    python scripts/audit_translation_chapters.py --translation cuv --download     # fetch the source URL
    DATABASE_URL=... python scripts/audit_translation_chapters.py --translation cuv --db
    DATABASE_URL=... python scripts/audit_translation_chapters.py --embeddings --all

``--embeddings`` checks the database for verses with no embedding, which semantic search cannot
find. It fails when a translation has more than ``--max-missing`` (default 0) of them, or no
verses at all. ``--all`` needs ``--db`` or ``--embeddings``.

Exit codes: 0 complete, 1 a gap (chapters or embeddings) was found, 2 usage error.
Fix chapter gaps: ``python scripts/load_bible.py --translation cuv --books "Revelation"``.
Fix missing embeddings: ``python scripts/create_azure_embeddings.py``.
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "api"))

from load_bible import (
    BIBLE_BOOKS,
    CHAPTER_COUNTS,
    expected_chapters,
    normalize_bible_data,
)  # noqa: E402
from translations import TRANSLATIONS, map_book_name  # noqa: E402

_REPO = Path(__file__).parent.parent


def audit_source(translation_code: str, data) -> dict:
    """Compare parsed source JSON with the canonical structure.

    Mirrors the loader: books are mapped with ``map_book_name`` and chapters are numbered by
    their position in the source list, so a hole in the source shows up here as the loader
    would see it.
    """
    config = TRANSLATIONS[translation_code]
    canonical = {b["name"] for b in BIBLE_BOOKS}
    normalized = normalize_bible_data(data, config["source"])

    found: dict[str, list[list[str]]] = {}
    unmapped: list[str] = []
    for index, book in enumerate(normalized):
        if isinstance(book, dict) and "name" in book:
            local_name, chapters = book["name"], book.get("chapters", [])
            name = map_book_name(local_name, translation_code)
        else:  # thiagobodruk-style list: books are positional
            local_name = name = (
                BIBLE_BOOKS[index]["name"] if index < len(BIBLE_BOOKS) else f"#{index}"
            )
            chapters = book.get("chapters", []) if isinstance(book, dict) else []
        if name in canonical:
            found[name] = chapters
        else:
            unmapped.append(local_name)

    missing_books = [b["name"] for b in BIBLE_BOOKS if b["name"] not in found]
    missing_chapters: dict[str, list[int]] = {}
    empty_chapters: dict[str, list[int]] = {}
    for name, chapters in found.items():
        expected = expected_chapters(translation_code, name)
        absent = list(range(len(chapters) + 1, expected + 1))
        if absent:
            missing_chapters[name] = absent
        empty = [
            i + 1
            for i, verses in enumerate(chapters[:expected])
            if not any((v or "").strip() for v in verses)
        ]
        if empty:
            empty_chapters[name] = empty

    return {
        "translation": translation_code,
        "unmapped_source_books": unmapped,
        "missing_books": missing_books,
        "missing_chapters": missing_chapters,
        "empty_chapters": empty_chapters,
    }


def has_gaps(report: dict) -> bool:
    return any(
        report[k]
        for k in ("unmapped_source_books", "missing_books", "missing_chapters", "empty_chapters")
    )


async def audit_db(translation_code: str, database_url: str) -> dict:
    """Chapters with no verse rows for the translation, straight from the database."""
    from db_url import asyncpg_engine_args
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from sqlalchemy.orm import sessionmaker

    url, connect_args = asyncpg_engine_args(database_url)
    engine = create_async_engine(url, connect_args=connect_args)
    maker = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with maker() as session:
        rows = (
            await session.execute(
                text("""
                    SELECT b.name, c.number
                    FROM chapters c JOIN books b ON b.id = c.book_id
                    WHERE NOT EXISTS (
                        SELECT 1 FROM verses v
                        WHERE v.book_id = c.book_id AND v.chapter_number = c.number
                          AND v.translation = :code)
                    ORDER BY b.position, c.number
                    """),
                {"code": translation_code},
            )
        ).all()
    await engine.dispose()
    missing: dict[str, list[int]] = {}
    for name, number in rows:
        if number <= expected_chapters(translation_code, name):  # skip allowed absences
            missing.setdefault(name, []).append(number)
    whole = [n for n, chs in missing.items() if len(chs) == expected_chapters(translation_code, n)]
    return {
        "translation": translation_code,
        "unmapped_source_books": [],
        "missing_books": whole,
        "missing_chapters": {n: c for n, c in missing.items() if n not in whole},
        "empty_chapters": {},
    }


async def embedding_counts(session) -> dict[str, tuple[int, int]]:
    """``{translation: (verses, verses without an embedding)}`` for every translation with rows."""
    from sqlalchemy import text

    rows = (
        await session.execute(
            text(
                "SELECT translation, COUNT(*), COUNT(*) - COUNT(embedding) "
                "FROM verses GROUP BY translation"
            )
        )
    ).all()
    return {code: (verses, missing) for code, verses, missing in rows}


async def audit_embeddings(codes: list[str], database_url: str) -> list[dict]:
    """Embedding coverage for each of ``codes``; a code with no rows reports zero verses."""
    from db_url import asyncpg_engine_args
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from sqlalchemy.orm import sessionmaker

    url, connect_args = asyncpg_engine_args(database_url)
    engine = create_async_engine(url, connect_args=connect_args)
    try:
        maker = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with maker() as session:
            counts = await embedding_counts(session)
    finally:
        await engine.dispose()
    reports = []
    for code in codes:
        verses, missing = counts.get(code, (0, 0))
        reports.append({"translation": code, "verses": verses, "missing_embeddings": missing})
    return reports


def embeddings_failed(report: dict, max_missing: int) -> bool:
    return report["verses"] == 0 or report["missing_embeddings"] > max_missing


def format_embedding_report(report: dict, max_missing: int) -> str:
    code, verses, missing = report["translation"], report["verses"], report["missing_embeddings"]
    head = f"Embedding audit for '{code}'"
    if verses == 0:
        return f"{head}\n  FAIL: no verses loaded for '{code}'"
    summary = f"{missing} of {verses} verses in '{code}' have no embedding"
    if not embeddings_failed(report, max_missing):
        return f"{head}\n  ok: {summary} (allowed: {max_missing})"
    return (
        f"{head}\n  FAIL: {summary} (allowed: {max_missing})\n"
        "  repair: python scripts/create_azure_embeddings.py"
    )


def format_report(report: dict) -> str:
    lines = [f"Chapter audit for '{report['translation']}'"]
    if not has_gaps(report):
        return "\n".join(lines + ["  complete: every canonical book and chapter has verse text"])
    if report["unmapped_source_books"]:
        lines.append(
            "  unmapped source books (loader skips them; fix the name map in "
            f"api/utils/translation_registry.py): {', '.join(report['unmapped_source_books'])}"
        )
    if report["missing_books"]:
        lines.append(f"  missing books: {', '.join(report['missing_books'])}")
    for label, key in (
        ("missing chapters", "missing_chapters"),
        ("empty chapters", "empty_chapters"),
    ):
        for book, chapters in report[key].items():
            lines.append(f"  {label}: {book} {', '.join(map(str, chapters))}")
    return "\n".join(lines)


def _load_source(code: str, file: str | None, download: bool):
    path = Path(file) if file else _REPO / "data" / "bible" / "translations" / f"{code}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    url = TRANSLATIONS[code].get("url")
    if not download or not url:
        raise SystemExit(
            f"No source file at {path}. Pass --file, or --download to fetch {url or '(no URL)'}."
        )
    import httpx

    response = httpx.get(url, follow_redirects=True, timeout=120.0)
    response.raise_for_status()
    return response.json()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--translation", "-t")
    parser.add_argument(
        "--all",
        action="store_true",
        help="With --db or --embeddings: audit every configured translation",
    )
    parser.add_argument("--file", help="Source JSON (default: data/bible/translations/<code>.json)")
    parser.add_argument("--download", action="store_true", help="Fetch the source URL if no file")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--db", action="store_true", help="Audit the database (DATABASE_URL) instead")
    mode.add_argument(
        "--embeddings",
        action="store_true",
        help="Audit the database (DATABASE_URL) for verses without an embedding",
    )
    parser.add_argument(
        "--max-missing",
        type=int,
        default=0,
        help="With --embeddings: unembedded verses allowed per translation (default 0)",
    )
    parser.add_argument("--json", action="store_true", help="Print the report as JSON")
    args = parser.parse_args(argv)
    if args.all and not (args.db or args.embeddings):
        print("--all needs --db or --embeddings", file=sys.stderr)
        return 2
    if not args.all and args.translation not in TRANSLATIONS:
        print(f"Unknown translation: {args.translation}", file=sys.stderr)
        return 2
    if args.embeddings and (args.file or args.download):
        print("--embeddings audits the database; drop --file/--download", file=sys.stderr)
        return 2
    if args.max_missing < 0:
        print("--max-missing cannot be negative", file=sys.stderr)
        return 2
    codes = list(TRANSLATIONS) if args.all else [args.translation]
    if args.db or args.embeddings:
        url = os.getenv("DATABASE_URL")
        if not url:
            flag = "--db" if args.db else "--embeddings"
            print(f"{flag} needs DATABASE_URL", file=sys.stderr)
            return 2
    if args.embeddings:
        coverage = asyncio.run(audit_embeddings(codes, url))
        for report in coverage:
            print(
                json.dumps(report, ensure_ascii=False, indent=2)
                if args.json
                else format_embedding_report(report, args.max_missing)
            )
        return 1 if any(embeddings_failed(r, args.max_missing) for r in coverage) else 0
    if args.db:
        reports = [asyncio.run(audit_db(code, url)) for code in codes]
    else:
        reports = [
            audit_source(args.translation, _load_source(args.translation, args.file, args.download))
        ]
    for report in reports:
        print(
            json.dumps(report, ensure_ascii=False, indent=2) if args.json else format_report(report)
        )
    return 1 if any(has_gaps(r) for r in reports) else 0


if __name__ == "__main__":
    sys.exit(main())
