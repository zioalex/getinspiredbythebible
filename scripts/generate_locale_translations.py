#!/usr/bin/env python3
"""Generate the web locale -> default-translation map (BITB-301).

The topic landing pages (``frontend/src/app/[locale]/topics``) render scripture
server-side in the locale's own default translation. The single source of truth for
that mapping is ``LANGUAGE_TRANSLATIONS`` / ``TRANSLATION_INFO`` in
``api/utils/language.py``; this script writes the subset the web app needs to

  - ``frontend/src/generated/localeTranslations.json``  ->  ``{locale: {code, name}}``

so the frontend never carries a second hand-written copy. Never hand-edit the JSON:
change ``api/utils/language.py`` and re-run

    python3 scripts/generate_locale_translations.py

--check   Regenerate in memory and diff against the committed file. Exits 1 (and prints
          a diff) when they differ. Safe for CI; makes no changes on disk.

The two dict literals are read with ``ast.literal_eval`` rather than imported, so the
script (and its ``--check``) runs with the standard library only: importing
``utils.language`` would pull in the whole API dependency tree. The pytest gate
``api/tests/test_locale_translation_map_parity.py`` imports the real module and proves the
committed JSON still equals the live values.
"""

from __future__ import annotations

import argparse
import ast
import difflib
import json
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_LANGUAGE_PY = _REPO_ROOT / "api" / "utils" / "language.py"
_OUT_PATH = _REPO_ROOT / "frontend" / "src" / "generated" / "localeTranslations.json"


def _literal_assignment(tree: ast.Module, name: str) -> object:
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    return ast.literal_eval(node.value)
    raise SystemExit(f"{_LANGUAGE_PY}: no top-level literal assignment named {name}")


def build_map(language_py: Path = _LANGUAGE_PY) -> dict[str, dict[str, str]]:
    """Return ``{locale: {"code": ..., "name": ...}}`` using each locale's default translation."""
    tree = ast.parse(language_py.read_text(encoding="utf-8"))
    language_translations = _literal_assignment(tree, "LANGUAGE_TRANSLATIONS")
    translation_info = _literal_assignment(tree, "TRANSLATION_INFO")
    result: dict[str, dict[str, str]] = {}
    for locale, codes in language_translations.items():
        code = codes[0]  # first translation in each list is the default
        result[locale] = {"code": code, "name": translation_info[code]["name"]}
    return result


def render(mapping: dict[str, dict[str, str]]) -> str:
    return json.dumps(mapping, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify the committed JSON matches api/utils/language.py; write nothing.",
    )
    args = parser.parse_args()

    generated = render(build_map())
    try:
        label = str(_OUT_PATH.relative_to(_REPO_ROOT))
    except ValueError:  # tests point _OUT_PATH at a temp file
        label = str(_OUT_PATH)

    if args.check:
        current = _OUT_PATH.read_text(encoding="utf-8") if _OUT_PATH.exists() else ""
        if current == generated:
            print(f"OK: {label} matches api/utils/language.py.")
            return 0
        print(
            f"FAIL: {label} is out of sync with api/utils/language.py.\n"
            "Run `python3 scripts/generate_locale_translations.py` and commit the result.\n",
            file=sys.stderr,
        )
        sys.stderr.writelines(
            difflib.unified_diff(
                current.splitlines(keepends=True),
                generated.splitlines(keepends=True),
                fromfile=label,
                tofile="generated",
            )
        )
        return 1

    _OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    _OUT_PATH.write_text(generated, encoding="utf-8")
    print(f"Wrote {label}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
