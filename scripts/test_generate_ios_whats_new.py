#!/usr/bin/env python3
"""Tests for scripts/generate_ios_whats_new.py (BITB-444)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = _SCRIPTS_DIR.parent
_spec = importlib.util.spec_from_file_location("generate_ios_whats_new", _SCRIPTS_DIR / "generate_ios_whats_new.py")
assert _spec is not None and _spec.loader is not None
gen = importlib.util.module_from_spec(_spec)
sys.modules["generate_ios_whats_new"] = gen
_spec.loader.exec_module(gen)

LOCALES = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]
CHANGELOG = (
    "# Changelog\n\n"
    "## [1.2.0](https://example.test/compare/v1.1.0...v1.2.0) (2026-01-05)\n\n- x\n\n"
    "## [1.1.0](https://example.test/compare/v1.0.0...v1.1.0) (2025-12-01)\n"
)


def make_repo(tmp_path: Path, version: str | None = "1.2.0", locales=tuple(LOCALES), changelog=CHANGELOG) -> Path:
    if version is not None:
        (tmp_path / ".release-please-manifest.json").write_text(json.dumps({".": version}), encoding="utf-8")
        folder = tmp_path / "release-notes" / version
        folder.mkdir(parents=True)
        for locale in locales:
            (folder / f"{locale}.md").write_text(f"- note {locale} \u00e9\n", encoding="utf-8")
    if changelog is not None:
        (tmp_path / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    return tmp_path


def load(root: Path) -> list:
    return json.loads(gen.build(root))


def test_all_locales_become_one_entry(tmp_path):
    entry = load(make_repo(tmp_path))[0]
    assert entry["version"] == "1.2.0"
    assert entry["date"] == "2026-01-05"
    assert entry["body"] == "- note en \u00e9"
    assert list(entry["notes"]) == LOCALES
    assert entry["notes"]["ko"] == "- note ko \u00e9"


def test_missing_manifest_gives_empty_list(tmp_path):
    assert gen.build(tmp_path) == "[]\n"


def test_missing_notes_folder_gives_empty_list(tmp_path):
    (tmp_path / ".release-please-manifest.json").write_text('{".": "9.9.9"}', encoding="utf-8")
    assert gen.build(tmp_path) == "[]\n"


def test_missing_english_gives_empty_list(tmp_path):
    root = make_repo(tmp_path, locales=("it", "de"))
    assert gen.build(root) == "[]\n"


def test_partial_locales_keep_only_present_ones(tmp_path):
    entry = load(make_repo(tmp_path, locales=("en", "it", "ko")))[0]
    assert list(entry["notes"]) == ["en", "it", "ko"]


def test_empty_locale_file_is_skipped(tmp_path):
    root = make_repo(tmp_path)
    (root / "release-notes" / "1.2.0" / "de.md").write_text("  \n", encoding="utf-8")
    assert "de" not in load(root)[0]["notes"]


def test_bad_manifest_gives_empty_list(tmp_path):
    (tmp_path / ".release-please-manifest.json").write_text("not json", encoding="utf-8")
    assert gen.build(tmp_path) == "[]\n"
    (tmp_path / ".release-please-manifest.json").write_text('{".": "latest"}', encoding="utf-8")
    assert gen.build(tmp_path) == "[]\n"


@pytest.mark.parametrize(
    "changelog, expected",
    [
        (CHANGELOG, "2026-01-05"),
        (None, ""),
        ("# Changelog\n\n## [0.0.1] (2020-01-01)\n", ""),
        ("## 1.2.0 (2026-02-02)\n", "2026-02-02"),
    ],
)
def test_date_lookup(tmp_path, changelog, expected):
    assert load(make_repo(tmp_path, changelog=changelog))[0]["date"] == expected


def test_output_is_deterministic(tmp_path):
    root = make_repo(tmp_path)
    assert gen.build(root) == gen.build(root)


def test_main_writes_then_check_passes_and_detects_staleness(tmp_path, capsys):
    root = make_repo(tmp_path)
    assert gen.main(["--check"], root=root) == 1
    assert gen.main([], root=root) == 0
    assert gen.main(["--check"], root=root) == 0
    (root / gen.OUTPUT).write_text("[]\n", encoding="utf-8")
    assert gen.main(["--check"], root=root) == 1
    assert "stale" in capsys.readouterr().err


def test_real_latest_release_notes_cover_all_11_languages():
    """A release whose notes folder lacks a language must be caught before it reaches the app."""
    version = gen.read_version(ROOT)
    assert version, "release-please manifest has no version"
    folder = ROOT / "release-notes" / version
    if not folder.is_dir():
        pytest.skip(f"release-notes/{version} does not exist: a release without notes is valid")
    missing = [locale for locale in LOCALES if not (folder / f"{locale}.md").is_file()]
    assert missing == []
    entry = json.loads(gen.build(ROOT))[0]
    assert sorted(entry["notes"]) == sorted(LOCALES)
