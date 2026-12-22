#!/usr/bin/env python3
"""Generate ios/App/VoxQuieta/Resources/whats_new.json for the iPhone "What's New" sheet (BITB-444).

The iPhone twin of the `generateWhatsNewJson` Gradle task in android/app/build.gradle.kts: it reads
the release version from `.release-please-manifest.json` (key ".") and the curated user notes from
`release-notes/<version>/<locale>.md` (11 languages), and writes one JSON list with the same shape
the Android app bundles:

    [{"version": "1.64.0", "date": "2026-12-13", "body": "<en notes>", "notes": {"en": "...", ...}}]

The list is `[]` when the release has no folder or no English notes, and then the app shows no
sheet. Stdlib only, no network. `--check` writes nothing and exits 1 when the committed file is
stale (the build workflows regenerate it before `xcodegen generate`).

    python3 scripts/generate_ios_whats_new.py            # rewrite the file
    python3 scripts/generate_ios_whats_new.py --check    # exit 1 when it is stale
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCALES = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]
OUTPUT = Path("ios/App/VoxQuieta/Resources/whats_new.json")
_VERSION = re.compile(r"^\d+\.\d+\.\d+$")


def read_version(root: Path) -> str | None:
    """The release version (key ".") of the release-please manifest, or None."""
    manifest = root / ".release-please-manifest.json"
    if not manifest.is_file():
        return None
    try:
        value = json.loads(manifest.read_text(encoding="utf-8")).get(".")
    except (ValueError, AttributeError):
        return None
    return value if isinstance(value, str) and _VERSION.match(value) else None


def read_date(root: Path, version: str) -> str:
    """The release date from CHANGELOG.md's `## [x.y.z](...) (YYYY-MM-DD)` heading, else ''."""
    changelog = root / "CHANGELOG.md"
    if not changelog.is_file():
        return ""
    pattern = re.compile(
        r"^##\s+\[?" + re.escape(version) + r"\]?(?:\([^)]*\))?\s+\((\d{4}-\d{2}-\d{2})\)",
        re.MULTILINE,
    )
    match = pattern.search(changelog.read_text(encoding="utf-8"))
    return match.group(1) if match else ""


def read_notes(root: Path, version: str) -> dict[str, str]:
    """Locale -> trimmed notes for every locale file that exists and is not empty."""
    folder = root / "release-notes" / version
    notes: dict[str, str] = {}
    for locale in LOCALES:
        path = folder / f"{locale}.md"
        if path.is_file():
            text = path.read_text(encoding="utf-8").strip()
            if text:
                notes[locale] = text
    return notes


def build(root: Path) -> str:
    """The file content: a one-entry list, or `[]` without a release folder or English notes."""
    version = read_version(root)
    notes = read_notes(root, version) if version else {}
    if version is None or "en" not in notes:
        return "[]\n"
    entry = {
        "version": version,
        "date": read_date(root, version),
        "body": notes["en"],
        "notes": notes,
    }
    return "[\n  " + json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n]\n"


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when the file is stale")
    args = parser.parse_args(argv)
    target = root / OUTPUT
    content = build(root)
    if args.check:
        current = target.read_text(encoding="utf-8") if target.is_file() else None
        if current != content:
            print(f"{OUTPUT} is stale: run python3 scripts/generate_ios_whats_new.py", file=sys.stderr)
            return 1
        print(f"{OUTPUT} is up to date")
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    print(f"wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
