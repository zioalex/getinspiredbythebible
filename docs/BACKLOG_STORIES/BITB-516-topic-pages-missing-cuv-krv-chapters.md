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

## Tooling shipped

- `python scripts/audit_translation_chapters.py --translation <code> [--download|--file F|--db]`
  lists unmapped source books, missing books, and missing or empty chapters (exit 1 on a gap).
- `python scripts/load_bible.py --translation <code> --books "Revelation,Lamentations"`
  re-loads only those books (upsert). Both are documented in `deployment/README.md`.

## Acceptance criteria

- [x] Audit and per-book reload tooling, with tests.
- [ ] Root cause recorded in this story (data gap or lookup bug).
- [ ] The three references above return 200 with the right translation.
- [ ] Regression test: a check that every chapter cited in `topics.json` exists for every
      translation, or the data/lookup test that would have caught the gap.
- [ ] Owner step: re-run `node frontend/scripts/validate-topics.mjs --api <production API> --out topics-review.md`
      after deploy; the report shows 0 failures.
