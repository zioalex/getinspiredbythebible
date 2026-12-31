"""Tests for scripts/audit_translation_chapters.py and load_bible --books (BITB-516)."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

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


# --- Embedding coverage (BITB-519) ---------------------------------------------------------

_SCRIPT = Path(__file__).parent / "audit_translation_chapters.py"


class _AllResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _EmbeddingSession:
    """Answers the grouped count query with `(translation, verses, missing)` rows."""

    def __init__(self, rows):
        self.rows = rows
        self.statements = []

    async def execute(self, statement, params=None):
        self.statements.append(str(statement))
        return _AllResult(self.rows)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class _FakeEngine:
    disposed = False

    async def dispose(self):
        self.disposed = True


def _rows(**overrides):
    """Every registered translation fully embedded; `overrides[code]` = (verses, missing) or None."""
    counts = {code: (100, 0) for code in TRANSLATIONS}
    counts.update(overrides)
    return [(code, *value) for code, value in counts.items() if value is not None]


def _fake_db(monkeypatch, rows):
    import sqlalchemy.ext.asyncio
    import sqlalchemy.orm

    engine, session = _FakeEngine(), _EmbeddingSession(rows)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost/db")
    monkeypatch.setattr(sqlalchemy.ext.asyncio, "create_async_engine", lambda *a, **k: engine)
    monkeypatch.setattr(sqlalchemy.orm, "sessionmaker", lambda *a, **k: lambda: session)
    return engine, session


@pytest.mark.asyncio
async def test_embedding_counts_uses_one_grouped_query():
    session = _EmbeddingSession([("cuv", 10, 3)])
    assert await audit.embedding_counts(session) == {"cuv": (10, 3)}
    assert len(session.statements) == 1
    assert "GROUP BY translation" in session.statements[0]


def test_all_embedded_passes(monkeypatch, capsys):
    engine, _ = _fake_db(monkeypatch, _rows())
    assert audit.main(["--embeddings", "--all"]) == 0
    assert "FAIL" not in capsys.readouterr().out
    assert engine.disposed


def test_missing_embeddings_fail_naming_translation_and_count(monkeypatch, capsys):
    _fake_db(monkeypatch, _rows(cuv=(100, 7)))
    assert audit.main(["--embeddings", "--all"]) == 1
    out = capsys.readouterr().out
    assert "7 of 100 verses in 'cuv' have no embedding" in out
    assert "python scripts/create_azure_embeddings.py" in out
    assert out.count("FAIL") == 1


def test_translation_without_verses_fails(monkeypatch, capsys):
    _fake_db(monkeypatch, _rows(krv=None))
    assert audit.main(["--embeddings", "--all", "--max-missing", "1000"]) == 1
    assert "no verses loaded for 'krv'" in capsys.readouterr().out


def test_unregistered_database_translation_is_ignored(monkeypatch, capsys):
    _fake_db(monkeypatch, _rows() + [("legacy", 50, 50)])
    assert audit.main(["--embeddings", "--all"]) == 0
    assert "legacy" not in capsys.readouterr().out


def test_single_translation_ignores_the_others(monkeypatch):
    _fake_db(monkeypatch, _rows(cuv=(100, 7)))
    assert audit.main(["--embeddings", "-t", "krv"]) == 0
    assert audit.main(["--embeddings", "-t", "cuv"]) == 1


@pytest.mark.parametrize("missing,expected", [(5, 0), (6, 1)])
def test_max_missing_boundary(monkeypatch, missing, expected):
    _fake_db(monkeypatch, _rows(cuv=(100, missing)))
    assert audit.main(["--embeddings", "--all", "--max-missing", "5"]) == expected


def test_embeddings_json_output(monkeypatch, capsys):
    _fake_db(monkeypatch, _rows(cuv=(100, 7)))
    assert audit.main(["--embeddings", "-t", "cuv", "--json"]) == 1
    assert json.loads(capsys.readouterr().out) == {
        "translation": "cuv",
        "verses": 100,
        "missing_embeddings": 7,
    }


@pytest.mark.parametrize(
    "argv",
    [
        ["--embeddings", "--db", "--all"],
        ["--embeddings", "-t", "cuv", "--file", "x.json"],
        ["--embeddings", "-t", "cuv", "--download"],
        ["--embeddings", "--all", "--max-missing", "-1"],
        ["--embeddings", "-t", "nope"],
        ["--embeddings", "--all"],  # no DATABASE_URL
    ],
)
def test_embeddings_usage_errors_exit_2(argv, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    try:
        code = audit.main(argv)
    except SystemExit as exc:  # argparse rejects the mutually exclusive flags itself
        code = exc.code
    assert code == 2


@pytest.mark.parametrize("missing,expected", [(7, 1), (0, 0)])
def test_embeddings_script_entrypoint(missing, expected):
    """Run as `python scripts/audit_translation_chapters.py --embeddings --all`, with a fake DB."""
    driver = f"""
import runpy, sys
import sqlalchemy.ext.asyncio as sa

class Result:
    def all(self):
        return {_rows(cuv=(100, missing))!r}

class Session:
    def __init__(self, *a, **k): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *exc): return False
    async def execute(self, *a, **k): return Result()

class Engine:
    async def dispose(self): pass

sa.create_async_engine = lambda *a, **k: Engine()
sa.AsyncSession = Session
sys.argv = [{str(_SCRIPT)!r}, "--embeddings", "--all"]
runpy.run_path({str(_SCRIPT)!r}, run_name="__main__")
"""
    env = {**os.environ, "DATABASE_URL": "postgresql://u:p@localhost/db"}
    result = subprocess.run(
        [sys.executable, "-c", driver], capture_output=True, text=True, env=env, check=False
    )
    assert result.returncode == expected, result.stderr
    assert f"{missing} of 100 verses in 'cuv' have no embedding" in result.stdout


def _seed_post_steps() -> list[dict]:
    path = Path(__file__).parent.parent / ".github" / "workflows" / "azure-deploy.yml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]["seed-database-post"]["steps"]


def _step(name: str) -> dict:
    return next(s for s in _seed_post_steps() if s.get("name") == name)


def test_embedding_audit_runs_after_generation_and_can_fail_the_job():
    names = [s.get("name") for s in _seed_post_steps()]
    audit_name = "Embedding coverage audit (all translations)"
    assert names.index(audit_name) > names.index("Generate Embeddings")
    step = _step(audit_name)
    assert step["if"] == "inputs.skip_embeddings != true && vars.AZURE_OPENAI_ENDPOINT != ''"
    assert "continue-on-error" not in step
    assert "--embeddings --all" in step["run"]


@pytest.mark.parametrize(
    "name,heading",
    [
        ("Chapter coverage audit (all translations)", "## Chapter coverage audit"),
        ("Embedding coverage audit (all translations)", "## Embedding coverage audit"),
    ],
)
def test_audit_step_fails_when_the_script_fails(tmp_path, name, heading):
    """GitHub runs `run:` with `bash -e`; piping into tee must not swallow the exit status."""
    stub = tmp_path / "python"
    # Only the audit fails; the `python -c` that encodes the DB password must still succeed.
    stub.write_text(
        '#!/bin/sh\n[ "$1" = "-c" ] && exit 0\necho "stub audit output"\nexit 1\n',
        encoding="utf-8",
    )
    stub.chmod(0o755)
    summary = tmp_path / "summary.md"
    env = {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "GITHUB_STEP_SUMMARY": str(summary),
        "DB_USER": "u",
        "DB_PASS": "p",
        "DB_HOST": "h",
        "DB_NAME": "d",
    }
    result = subprocess.run(
        [shutil.which("bash"), "-e", "-c", _step(name)["run"]],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    written = summary.read_text(encoding="utf-8")
    assert heading in written and "stub audit output" in written
