"""Tests for scripts/audit_translation_chapters.py and load_bible --books (BITB-516)."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "api"))

import audit_translation_chapters as audit  # noqa: E402
from load_bible import (
    BIBLE_BOOKS,
    CHAPTER_ALLOWANCES,
    CHAPTER_COUNTS,
    expected_chapters,
    parse_books_arg,
)  # noqa: E402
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
        for number in range(1, expected_chapters(code, english) + 1):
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


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def scalar(self):
        return self._rows[0][0] if self._rows else None

    def fetchall(self):
        return self._rows


class _FakeSession:
    """Holds the (book, chapter) pairs a translation has; answers the loader's two queries."""

    def __init__(self, present):
        self.present = present

    async def execute(self, statement, params=None):
        if "COUNT(*)" in str(statement):
            return _Result([(len(self.present) * 25,)])
        return _Result(sorted(self.present))


def _all_chapters(skip=()):
    return {
        (name, n)
        for name, total in CHAPTER_COUNTS.items()
        for n in range(1, total + 1)
        if (name, n) not in skip
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "skip,expected",
    [
        ((), True),  # every standard chapter present: skip the reload
        (tuple(("Revelation", n) for n in range(1, 23)), False),  # BITB-516: a whole book
        ((("Lamentations", 3),), False),  # a single chapter inside a present book
    ],
)
async def test_check_translation_loaded_is_chapter_level(skip, expected):
    from load_bible import check_translation_loaded

    loaded, _ = await check_translation_loaded(_FakeSession(_all_chapters(skip)), "krv")
    assert loaded is expected


@pytest.mark.asyncio
async def test_empty_translation_is_not_loaded():
    from load_bible import check_translation_loaded

    assert (await check_translation_loaded(_FakeSession(set()), "krv"))[0] is False


@pytest.mark.asyncio
async def test_find_unloaded_chapters_and_description():
    from load_bible import describe_chapter_gaps, find_unloaded_chapters

    skip = [("Revelation", n) for n in range(1, 23)] + [("Lamentations", 3)]
    missing = await find_unloaded_chapters(_FakeSession(_all_chapters(skip)), "krv")
    assert missing == {"Lamentations": [3], "Revelation": list(range(1, 23))}
    assert describe_chapter_gaps(missing) == "Lamentations 3; Revelation (all 22 chapters)"


@pytest.mark.parametrize("code", ["hindi", "luther1912"])
def test_committed_translation_files_are_complete(code):
    """The manually committed sources (no download URL) must cover all 66 books."""
    report = audit.audit_source(code, audit._load_source(code, None, False))
    assert not audit.has_gaps(report), audit.format_report(report)


def test_all_requires_db(capsys):
    assert audit.main(["--all"]) == 2
    assert "--all needs --db" in capsys.readouterr().err


def test_script_entrypoint_prints_and_sets_exit_code(tmp_path):
    """Run it as `python scripts/audit_translation_chapters.py` (BITB-516).

    A rewrite once dropped the `if __name__ == "__main__"` block: the script then exited 0 with
    no output, and every test that imported `main()` still passed.
    """
    import subprocess

    script = Path(__file__).parent / "audit_translation_chapters.py"
    good = tmp_path / "good.json"
    good.write_text(json.dumps(_getbible_source("cuv")), encoding="utf-8")
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps(_getbible_source("cuv", empty={("Revelation", 21)})), encoding="utf-8"
    )
    ok = subprocess.run(
        [sys.executable, str(script), "-t", "cuv", "--file", str(good)],
        capture_output=True,
        text=True,
    )
    assert ok.returncode == 0
    assert "Chapter audit for 'cuv'" in ok.stdout and "complete" in ok.stdout
    gap = subprocess.run(
        [sys.executable, str(script), "-t", "cuv", "--file", str(bad)],
        capture_output=True,
        text=True,
    )
    assert gap.returncode == 1
    assert "empty chapters: Revelation 21" in gap.stdout


def test_schlachter_malachi_allowance_is_per_translation():
    """Hebrew versification: 3-chapter Malachi is complete for schlachter, a gap elsewhere."""
    assert CHAPTER_ALLOWANCES == {"schlachter": {"Malachi": 3}}
    hebrew = _getbible_source("schlachter")
    assert len(next(b for b in hebrew["books"] if b["name"] == "Maleachi")["chapters"]) == 3
    assert not audit.has_gaps(audit.audit_source("schlachter", hebrew))
    # the same 3-chapter book is an incomplete Malachi for a KJV-numbered translation
    kjv_numbered = _getbible_source("krv")
    malachi = next(
        b
        for b in kjv_numbered["books"]
        if len(b["chapters"]) == 4 and b["name"].startswith("말라기")
    )
    malachi["chapters"] = malachi["chapters"][:3]
    assert audit.audit_source("krv", kjv_numbered)["missing_chapters"] == {"Malachi": [4]}


@pytest.mark.asyncio
async def test_loader_check_honours_the_allowance():
    from load_bible import find_unloaded_chapters

    present = _all_chapters(skip={("Malachi", 4)})
    assert await find_unloaded_chapters(_FakeSession(present), "schlachter") == {}
    assert await find_unloaded_chapters(_FakeSession(present), "krv") == {"Malachi": [4]}


def test_web_song_of_songs_source_name_maps_to_canonical():
    """getBible serves WEB's Song of Solomon as "Song of Songs" (BITB-517)."""
    from translations import get_localized_book_name, map_book_name

    assert map_book_name("Song of Songs", "web") == "Song of Solomon"
    assert map_book_name("Song of Songs", "kjv") == "Song of Songs"  # alias is web-only
    # the alias must not make web look localized: display names stay English
    assert get_localized_book_name("Song of Solomon", "web") == "Song of Solomon"
    assert TRANSLATIONS["web"]["book_names"] is None


def test_web_source_with_feed_name_is_complete_and_without_alias_is_not(monkeypatch):
    source = {"books": []}
    for meta in BIBLE_BOOKS:
        name = "Song of Songs" if meta["name"] == "Song of Solomon" else meta["name"]
        chapters = [
            {"verses": [{"verse": 1, "text": "text"}]}
            for _ in range(expected_chapters("web", meta["name"]))
        ]
        source["books"].append({"name": name, "chapters": chapters})
    assert not audit.has_gaps(audit.audit_source("web", source))
    # without the alias the book is reported unmapped and missing: the BITB-517 bug
    monkeypatch.setitem(TRANSLATIONS["web"], "source_book_aliases", {})
    report = audit.audit_source("web", source)
    assert report["unmapped_source_books"] == ["Song of Songs"]
    assert report["missing_books"] == ["Song of Solomon"]
