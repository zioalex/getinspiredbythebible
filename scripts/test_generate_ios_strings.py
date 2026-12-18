#!/usr/bin/env python3
"""Tests for scripts/generate_ios_strings.py (BITB-429 slice P1)."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = _SCRIPTS_DIR.parent
_spec = importlib.util.spec_from_file_location(
    "generate_ios_strings", _SCRIPTS_DIR / "generate_ios_strings.py"
)
assert _spec is not None and _spec.loader is not None
gen = importlib.util.module_from_spec(_spec)
sys.modules["generate_ios_strings"] = gen
_spec.loader.exec_module(gen)

LANGUAGES = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]
NON_ENGLISH = LANGUAGES[1:]
# chat placeholder, send, stop, new chat, settings, session limit (BITB-429 acceptance criteria).
CORE_KEYS = [
    "chat.placeholder",
    "chat.send",
    "chat.stop",
    "chat.newChat",
    "chat.settings",
    "chat.sessionLimit",
]


@pytest.fixture(scope="module")
def catalog() -> dict:
    path = ROOT / gen.CATALOG
    return json.loads(path.read_text(encoding="utf-8"))["strings"]


@pytest.fixture(scope="module")
def code_keys() -> dict[str, str]:
    return gen.parse_swift_strings(ROOT / gen.STRINGS_SWIFT)


def value(catalog: dict, key: str, lang: str) -> str:
    return catalog[key]["localizations"][lang]["stringUnit"]["value"]


@pytest.fixture
def sandbox(tmp_path: Path) -> Path:
    """A minimal copy of the repository inputs the generator reads."""
    for rel in (gen.STRINGS_SWIFT, gen.CATALOG, gen.TRANSLATIONS):
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, target)
    for lang in LANGUAGES:
        folder = "values" if lang == "en" else f"values-{lang}"
        target = tmp_path / gen.ANDROID_RES / folder / "strings.xml"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / gen.ANDROID_RES / folder / "strings.xml", target)
    return tmp_path


# ------------------------------------------------------------ committed catalog


def test_catalog_has_exactly_the_keys_used_in_strings_swift(catalog, code_keys):
    assert len(code_keys) >= 47
    assert set(catalog) == set(code_keys)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_key_is_present_and_non_empty_in_every_language(catalog, code_keys, lang):
    for key in code_keys:
        assert value(catalog, key, lang).strip(), f"{key} [{lang}]"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_core_strings_are_non_empty_and_translated(catalog, lang):
    for key in CORE_KEYS:
        text = value(catalog, key, lang)
        assert text.strip(), f"{key} [{lang}]"
        if lang != "en":
            assert text != value(catalog, key, "en"), f"{key} [{lang}] equals English"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_session_limit_keeps_exactly_one_number_placeholder(catalog, lang):
    assert value(catalog, "chat.sessionLimit", lang).count("%lld") == 1
    assert gen.placeholders(value(catalog, "chat.sessionLimit", lang)) == ["%lld"]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_placeholders_match_english_for_every_key(catalog, code_keys, lang):
    for key in code_keys:
        assert gen.placeholders(value(catalog, key, lang)) == gen.placeholders(
            value(catalog, key, "en")
        ), f"{key} [{lang}]"


def test_committed_catalog_is_up_to_date():
    assert gen.main(["--check"]) == 0


def test_generation_is_idempotent(sandbox):
    first = (sandbox / gen.CATALOG).read_text(encoding="utf-8")
    assert gen.main(["--root", str(sandbox)]) == 0
    second = (sandbox / gen.CATALOG).read_text(encoding="utf-8")
    assert gen.main(["--root", str(sandbox)]) == 0
    assert first == second == (sandbox / gen.CATALOG).read_text(encoding="utf-8")
    assert second == (ROOT / gen.CATALOG).read_text(encoding="utf-8")


# ------------------------------------------------------------ sources


@pytest.mark.parametrize("lang", NON_ENGLISH)
def test_android_sourced_keys_come_from_android(catalog, lang):
    _translations, sources, problems = gen.build(ROOT)
    assert problems == []
    android_en = gen.load_android(ROOT, "en")
    android = gen.load_android(ROOT, lang)
    # chat.send is "Send" in Android too: the iOS string must be Android's text, not authored.
    assert sources["chat.send"][lang] == "android"
    assert value(catalog, "chat.send", lang) == android["chat_send_button"]
    assert android_en["chat_send_button"] == "Send"
    assert sources["chat.sessionLimit"][lang] == "android"
    assert value(catalog, "chat.sessionLimit", lang) == android["error_session_limit"]
    # iOS-only wording is authored.
    assert sources["chat.placeholder"][lang] == "authored"


def test_android_placeholders_are_converted():
    assert gen._to_ios_placeholders("You've had %1$d messages, %2$s") == (
        "You've had %lld messages, %@"
    )
    assert gen._unescape_android('You\\\'ve \\"x\\" \\u00e9') == 'You\'ve "x" é'


def test_swift_parser_reads_keys_unicode_and_placeholders(tmp_path):
    swift = tmp_path / "Strings.swift"
    swift.write_text(
        'tr(localized: "a.b", defaultValue: "Hi \\u{1F333} %lld")\n'
        'tr(localized: "c.d", defaultValue: "Say \\"x\\"")\n',
        encoding="utf-8",
    )
    assert gen.parse_swift_strings(swift) == {"a.b": "Hi 🌳 %lld", "c.d": 'Say "x"'}


# ------------------------------------------------------------ --check failures


def test_check_fails_on_a_deleted_translation(sandbox, capsys):
    path = sandbox / gen.TRANSLATIONS
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["chat.placeholder"]["ko"]
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert gen.main(["--check", "--root", str(sandbox)]) == 1
    assert "chat.placeholder" in capsys.readouterr().err


def test_check_fails_on_a_changed_placeholder(sandbox, capsys):
    path = sandbox / gen.TRANSLATIONS
    data = json.loads(path.read_text(encoding="utf-8"))
    data["config.error.missing"]["de"] = "Fehlt"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert gen.main(["--check", "--root", str(sandbox)]) == 1
    assert "placeholder mismatch" in capsys.readouterr().err


def test_check_fails_on_a_stale_catalog(sandbox, capsys):
    path = sandbox / gen.CATALOG
    path.write_text(path.read_text(encoding="utf-8").replace('"Send"', '"Sent"'), encoding="utf-8")
    assert gen.main(["--check", "--root", str(sandbox)]) == 1
    assert "stale" in capsys.readouterr().err


def test_check_fails_on_a_new_key_with_no_translations(sandbox, capsys):
    path = sandbox / gen.STRINGS_SWIFT
    path.write_text(
        path.read_text(encoding="utf-8")
        + '\n    static var x: String { tr(localized: "new.key", defaultValue: "Brand new") }\n',
        encoding="utf-8",
    )
    assert gen.main(["--check", "--root", str(sandbox)]) == 1
    assert "'new.key'" in capsys.readouterr().err


def test_check_fails_on_an_authored_entry_for_an_unused_key(sandbox, capsys):
    path = sandbox / gen.TRANSLATIONS
    data = json.loads(path.read_text(encoding="utf-8"))
    data["gone.key"] = {lang: "x" for lang in NON_ENGLISH}
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert gen.main(["--check", "--root", str(sandbox)]) == 1
    assert "gone.key" in capsys.readouterr().err
