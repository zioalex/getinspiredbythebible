"""Tests for scripts/audit_translation_chapters.py and load_bible --books (BITB-516)."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "api"))

import audit_translation_chapters as audit  # noqa: E402
from load_bible import BIBLE_BOOKS, CHAPTER_COUNTS, parse_books_arg  # noqa: E402
from translations import TRANSLATIONS  # noqa: E402


def _getbible_source(code: str, omit=(), empty=(), rename=None):
    """Build a getBible-shaped source for `code` with deliberate gaps.

    `omit`: english book names to leave out; `empty`: (book, chapter) with no verse text;
    `rename`: {english: source name} for a book whose source name the loader cannot map.
    """
    names = TRANSLATIONS[code]["book_names"]
    local = {english: local_name for local_name, english in names.items()}
    books = []
    for meta in BIBLE_BOOKS:
        english = meta["name"]
        if english in omit:
            continue
        chapters = []
        for number in range(1, CHAPTER_COUNTS.get(english, 1) + 1):
            text = "" if (english, number) in empty else "text"
            chapters.append({"verses": [{"verse": 1, "text": text}]})
        books.append({"name": (rename or {}).get(english, local[english]), "chapters": chapters})
    return {"books": books}


@pytest.mark.parametrize("code", ["cuv", "krv"])
def test_complete_source_has_no_gaps(code):
    report = audit.audit_source(code, _getbible_source(code))
    assert not audit.has_gaps(report), report
    assert "complete" in audit.format_report(report)


@pytest.mark.parametrize(
    "code,book,chapter", [("cuv", "Revelation", 21), ("krv", "Lamentations", 3)]
)
def test_empty_chapter_is_reported(code, book, chapter):
    report = audit.audit_source(code, _getbible_source(code, empty={(book, chapter)}))
    assert report["empty_chapters"] == {book: [chapter]}
    assert report["missing_books"] == []
    assert f"empty chapters: {book} {chapter}" in audit.format_report(report)


def test_missing_book_is_reported():
    report = audit.audit_source("krv", _getbible_source("krv", omit={"Lamentations"}))
    assert report["missing_books"] == ["Lamentations"]
    assert audit.has_gaps(report)


def test_unmapped_source_book_is_reported_not_silently_dropped():
    source = _getbible_source("cuv", rename={"Revelation": "Unmappable Name"})
    report = audit.audit_source("cuv", source)
    assert report["unmapped_source_books"] == ["Unmappable Name"]
    assert report["missing_books"] == ["Revelation"]


def test_truncated_book_lists_the_missing_chapters():
    source = _getbible_source("cuv")
    revelation = source["books"][-1]  # canonical order: Revelation is last
    assert len(revelation["chapters"]) == 22
    revelation["chapters"] = revelation["chapters"][:20]
    report = audit.audit_source("cuv", source)
    assert report["missing_chapters"] == {"Revelation": [21, 22]}


def test_main_exit_codes(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    good = tmp_path / "good.json"
    good.write_text(json.dumps(_getbible_source("cuv")), encoding="utf-8")
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps(_getbible_source("cuv", empty={("Revelation", 21)})), encoding="utf-8"
    )
    assert audit.main(["-t", "cuv", "--file", str(good)]) == 0
    assert audit.main(["-t", "cuv", "--file", str(bad), "--json"]) == 1
    printed = capsys.readouterr().out
    assert json.loads(printed[printed.index("{") :])["empty_chapters"] == {"Revelation": [21]}
    assert audit.main(["-t", "nope"]) == 2
    assert audit.main(["-t", "cuv", "--db"]) == 2  # no DATABASE_URL


def test_chapter_counts_cover_all_books():
    assert set(CHAPTER_COUNTS) == {b["name"] for b in BIBLE_BOOKS}
    assert sum(CHAPTER_COUNTS.values()) == 1189


class TestParseBooksArg:
    def test_canonicalizes_case_and_dedupes(self):
        assert parse_books_arg("revelation, LAMENTATIONS ,Revelation") == [
            "Revelation",
            "Lamentations",
        ]

    def test_numbered_book(self):
        assert parse_books_arg("1 corinthians") == ["1 Corinthians"]

    def test_unknown_book_raises_naming_it(self):
        with pytest.raises(ValueError, match="Revelations"):
            parse_books_arg("Revelations,Lamentations")

    def test_empty_raises(self):
        with pytest.raises(ValueError):
            parse_books_arg(" , ")


@pytest.mark.parametrize(
    "code,source_name,english",
    [
        # The names getBible actually serves (BITB-516). The Phase 2 config used the
        # Simplified "启示录" and the spaceless "예레미야애가", so these two books were
        # skipped as "Unknown book" when cuv/krv were first loaded.
        ("cuv", "啟示錄", "Revelation"),
        ("krv", "예레미야 애가", "Lamentations"),
    ],
)
def test_real_getbible_book_names_map_to_canonical(code, source_name, english):
    from translations import map_book_name

    assert map_book_name(source_name, code) == english
