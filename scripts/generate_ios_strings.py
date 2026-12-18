#!/usr/bin/env python3
"""Generate the iOS string catalog (BITB-429 slice P1).

Inputs:
  * ios/App/VoxQuieta/Presentation/Support/Strings.swift: the L10n keys and English defaults.
  * android/app/src/main/res/values*/strings.xml: translations, used for a key when an Android
    string has exactly the same English text (placeholders normalised: %1$d -> %lld, %s -> %@).
  * ios/Localization/ios_translations.json: authored translations for every other key.

Output: ios/App/VoxQuieta/Resources/Localizable.xcstrings (deterministic).

    python3 scripts/generate_ios_strings.py            # write the catalog
    python3 scripts/generate_ios_strings.py --check    # exit 1 when stale or incomplete

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

LANGUAGES = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]
SOURCE_LANGUAGE = "en"

ROOT = Path(__file__).resolve().parent.parent
STRINGS_SWIFT = "ios/App/VoxQuieta/Presentation/Support/Strings.swift"
CATALOG = "ios/App/VoxQuieta/Resources/Localizable.xcstrings"
TRANSLATIONS = "ios/Localization/ios_translations.json"
ANDROID_RES = "android/app/src/main/res"

_ENTRY = re.compile(r'localized:\s*"([^"]+)",\s*defaultValue:\s*"((?:[^"\\]|\\.)*)"')
_SWIFT_ESCAPE = re.compile(r"\\(u\{[0-9A-Fa-f]+\}|.)")
_PLACEHOLDER = re.compile(r"%(?:\d+\$)?(?:lld|ld|d|@|s)")
_ANDROID_PLACEHOLDER = re.compile(r"%(?:(\d+)\$)?([sd])")
_ANDROID_ESCAPE = re.compile(r"\\(u[0-9A-Fa-f]{4}|.)")


def _unescape_swift(text: str) -> str:
    simple = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "'": "'"}

    def repl(match: re.Match[str]) -> str:
        token = match.group(1)
        if token.startswith("u{"):
            return chr(int(token[2:-1], 16))
        return simple.get(token, token)

    return _SWIFT_ESCAPE.sub(repl, text)


def parse_swift_strings(path: Path) -> dict[str, str]:
    """Key -> English default, in source order, from the L10n helper calls."""
    entries: dict[str, str] = {}
    for key, default in _ENTRY.findall(path.read_text(encoding="utf-8")):
        if key in entries:
            raise ValueError(f"duplicate L10n key {key!r} in {path}")
        entries[key] = _unescape_swift(default)
    return entries


def _unescape_android(text: str) -> str:
    simple = {"n": "\n", "t": "\t", "'": "'", '"': '"', "@": "@", "?": "?", "\\": "\\"}

    def repl(match: re.Match[str]) -> str:
        token = match.group(1)
        if token.startswith("u") and len(token) == 5:
            return chr(int(token[1:], 16))
        return simple.get(token, token)

    return _ANDROID_ESCAPE.sub(repl, text)


def _to_ios_placeholders(text: str) -> str:
    return _ANDROID_PLACEHOLDER.sub(lambda m: "%lld" if m.group(2) == "d" else "%@", text)


def load_android(root: Path, language: str) -> dict[str, str]:
    """Android string name -> text with iOS placeholders, for one language."""
    folder = "values" if language == SOURCE_LANGUAGE else f"values-{language}"
    path = root / ANDROID_RES / folder / "strings.xml"
    result: dict[str, str] = {}
    for node in ET.parse(path).getroot():
        if node.tag != "string" or node.get("translatable") == "false":
            continue
        if len(node) or node.text is None:
            continue
        result[node.get("name", "")] = _to_ios_placeholders(_unescape_android(node.text))
    return result


def placeholders(text: str) -> list[str]:
    """Placeholders in order, normalised so %d/%ld/%lld compare equal and %s equals %@."""
    out = []
    for token in _PLACEHOLDER.findall(text):
        out.append("%lld" if token.endswith("d") else "%@")
    return out


def load_authored(root: Path) -> dict[str, dict[str, str]]:
    data = json.loads((root / TRANSLATIONS).read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def build(root: Path) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]], list[str]]:
    """Return (translations key -> lang -> text, sources key -> lang -> origin, problems)."""
    english = parse_swift_strings(root / STRINGS_SWIFT)
    authored = load_authored(root)
    android = {lang: load_android(root, lang) for lang in LANGUAGES}
    android_en = android[SOURCE_LANGUAGE]
    by_text: dict[str, list[str]] = {}
    for name, text in android_en.items():
        by_text.setdefault(text, []).append(name)

    problems: list[str] = []
    for key in authored:
        if key not in english:
            problems.append(f"{TRANSLATIONS}: key {key!r} is not used in Strings.swift")

    translations: dict[str, dict[str, str]] = {}
    sources: dict[str, dict[str, str]] = {}
    for key, text in english.items():
        translations[key] = {SOURCE_LANGUAGE: text}
        sources[key] = {SOURCE_LANGUAGE: "source"}
        names = by_text.get(text, [])
        if names and key in authored:
            problems.append(
                f"{TRANSLATIONS}: key {key!r} has Android string {names[0]!r} with identical "
                "English; remove the authored entry (Android wins)"
            )
        for lang in LANGUAGES:
            if lang == SOURCE_LANGUAGE:
                continue
            value = None
            origin = ""
            if names:
                for name in names:
                    candidate = android[lang].get(name)
                    if candidate:
                        value, origin = candidate, "android"
                        break
            elif key in authored and authored[key].get(lang):
                value, origin = authored[key][lang], "authored"
            if value is None:
                problems.append(f"missing translation: {key!r} [{lang}]")
                continue
            translations[key][lang] = value
            sources[key][lang] = origin
    for key, per_lang in translations.items():
        wanted = placeholders(per_lang[SOURCE_LANGUAGE])
        for lang, value in per_lang.items():
            if placeholders(value) != wanted:
                problems.append(
                    f"placeholder mismatch: {key!r} [{lang}] has {placeholders(value)}, "
                    f"English has {wanted}"
                )
    return translations, sources, problems


def render(translations: dict[str, dict[str, str]]) -> str:
    strings = {}
    for key, per_lang in translations.items():
        strings[key] = {
            "extractionState": "manual",
            "localizations": {
                lang: {"stringUnit": {"state": "translated", "value": value}}
                for lang, value in per_lang.items()
            },
        }
    catalog = {"sourceLanguage": SOURCE_LANGUAGE, "strings": strings, "version": "1.0"}
    return json.dumps(catalog, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail when the catalog is stale")
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root (tests)")
    args = parser.parse_args(argv)
    root: Path = args.root

    translations, _sources, problems = build(root)
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    if problems:
        return 1
    expected = render(translations)
    target = root / CATALOG
    if args.check:
        current = target.read_text(encoding="utf-8") if target.exists() else None
        if current != expected:
            print(
                f"error: {CATALOG} is stale; run python3 scripts/generate_ios_strings.py",
                file=sys.stderr,
            )
            return 1
        print(f"ok: {len(translations)} keys x {len(LANGUAGES)} languages, catalog up to date")
        return 0
    if not target.exists() or target.read_text(encoding="utf-8") != expected:
        target.write_text(expected, encoding="utf-8")
        print(f"wrote {CATALOG} ({len(translations)} keys x {len(LANGUAGES)} languages)")
    else:
        print(f"{CATALOG} already up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
