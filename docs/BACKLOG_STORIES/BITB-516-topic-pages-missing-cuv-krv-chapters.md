---
id: BITB-516
status: todo
priority: P1
kind: fix
milestone: R3
size: S
created: 2026-12-27
depends_on: [BITB-301]
---

# BITB-516: Topic Pages Fail for zh and ko: `cuv` Revelation 21 and `krv` Lamentations 3 Return 404

**Found by:** the BITB-301 topic verse review (PR 1463), `validate-topics.mjs` against the
production API: 1846 reference/translation pairs, 3 returned HTTP 404 on the chapter endpoint.

## Problem

`GET /api/v1/scripture/chapter/<book>/<n>?translation=<code>` answers 404 for:

| Topic | Reference | Translation | Locale |
|---|---|---|---|
| grief | Revelation 21:4 | `cuv` | zh |
| hope | Lamentations 3:22-23 | `krv` | ko |
| patience | Lamentations 3:25-26 | `krv` | ko |

The same chapters resolve for the other 11 translations, so the chapters look missing from
the `cuv` and `krv` data (not confirmed: it could also be a book-name or lookup bug). The
topic page throws on any non-200 (`frontend/src/lib/topics.ts`, by design: no partial list is
rendered or cached), so `/zh/topics/grief`, `/ko/topics/hope` and `/ko/topics/patience`
cannot render until this is fixed.

## Requirements

- Find out why those two chapters 404 for those two translations: missing rows, or a lookup bug.
- Fix it at the source (load the missing chapters, or fix the lookup) rather than swapping
  verses, so chat and search benefit too. If the data cannot be had, swap the references for
  those translations via `overrides` in `frontend/content/topics.json`.
- Check whether other chapters are missing from `cuv` and `krv` beyond the three cited here.

## Root cause (2026-12-27)

Production audit (`--db`): `cuv` has no rows for Revelation and `krv` none for Lamentations (whole
books). The getBible sources are complete (`cus.json`: `啟示錄`, 22 chapters; `korean.json`:
`예레미야 애가`, 5 chapters) and today's name map resolves both. The original Phase 2 config
(2026-03-08, #261) mapped Revelation from the Simplified `启示录` and Lamentations from the
spaceless `예레미야애가`, which do not match the feed, so the loader skipped both as "Unknown
book". The map was corrected on 2026-03-09 (#284), but `load_bible.py` skips a translation that
already has 30,000+ verses, so production was never re-loaded. Fix: re-load the two books (no
code change needed); a test now pins the real feed names and the loader warns when canonical
books are not loaded.

## Tooling shipped

- `python scripts/audit_translation_chapters.py --translation <code> [--download|--file F|--db]`
  lists unmapped source books, missing books, and missing or empty chapters (exit 1 on a gap).
- `python scripts/load_bible.py --translation <code> --books "Revelation,Lamentations"`
  re-loads only those books (upsert). Both are documented in `deployment/README.md`.

## Acceptance criteria

- [x] Audit and per-book reload tooling, with tests.
- [x] Root cause recorded below.
- [ ] The three references above return 200 with the right translation.
- [ ] Regression test: a check that every chapter cited in `topics.json` exists for every
      translation, or the data/lookup test that would have caught the gap.
- [ ] Owner step: re-run `node frontend/scripts/validate-topics.mjs --api <production API> --out topics-review.md`
      after deploy; the report shows 0 failures.
