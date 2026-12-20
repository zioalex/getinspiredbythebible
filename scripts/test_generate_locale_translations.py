#!/usr/bin/env python3
"""Tests for scripts/generate_locale_translations.py (BITB-301). Stdlib + pytest only."""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_locale_translations as gen

_SCRIPT = Path(gen.__file__)


def test_build_map_covers_all_eleven_locales():
    mapping = gen.build_map()
    assert sorted(mapping) == sorted(
        ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]
    )
    assert mapping["en"]["code"] == "web"  # first of ["web", "kjv"]
    assert mapping["de"]["code"] == "luther1912"
    assert all(entry["name"] for entry in mapping.values())


def test_render_round_trips_and_ends_with_newline():
    text = gen.render(gen.build_map())
    assert text.endswith("\n")
    assert json.loads(text) == gen.build_map()


def test_check_passes_on_committed_file():
    result = subprocess.run(
        [sys.executable, str(_SCRIPT), "--check"], check=False, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def test_check_fails_when_file_is_stale(monkeypatch, tmp_path):
    stale = tmp_path / "localeTranslations.json"
    stale.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(gen, "_OUT_PATH", stale)
    monkeypatch.setattr(sys, "argv", ["generate_locale_translations.py", "--check"])
    assert gen.main() == 1
