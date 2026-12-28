---
id: BITB-520
status: todo
priority: P3
kind: fix
milestone: R3
size: S
created: 2026-12-27
depends_on: []
---

# BITB-520: Chinese Revelation Reference Shows Traditional "啟示錄" Next to Simplified Text

**Found by:** the BITB-301 topic verse review: every `cuv` book comes back Simplified (`约翰福音`, `诗篇`,
`彼得前书`) except Revelation, which is `啟示錄`.

## Problem

`ENGLISH_TO_CHINESE["Revelation"]` in `api/utils/translation_registry.py` is the Traditional `啟示錄`
because the same entry doubles as the reverse mapping for the name getBible serves. Chat citations,
topic pages and the chapter endpoint therefore label the book in Traditional characters in a Simplified
UI. Several tests pin the Traditional form (`api/tests/test_utils_coverage.py`, `test_translations.py`,
`test_book_names_comprehensive.py`, `test_chinese_script.py`, `test_verse_parser.py`).

## Requirements

- Make the displayed name `启示录` and keep `啟示錄` as an alias that still maps to Revelation, so the
  loader, `normalize_book_name` and the three verse parsers keep accepting both.
- Update the tests that pin the Traditional name; mirror the change in the frontend and Android parsers
  if they list the name.
- Keep the real feed name pinned by `scripts/test_audit_translation_chapters.py`.

## Acceptance criteria

- [ ] `get_localized_book_name("Revelation", "cuv")` is `启示录`; `啟示錄` and `启示录` both parse
- [ ] Chapter endpoint and topic pages show `启示录 21:4`
- [ ] Parity test across backend, frontend and Android for both spellings
