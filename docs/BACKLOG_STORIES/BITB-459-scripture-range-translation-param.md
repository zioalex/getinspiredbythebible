---
id: BITB-459
status: done
priority: P2
kind: chore
size: S
created: 2026-12-20
prs: [1591]
follow_ups: [BITB-570]
depends_on: []
---

# BITB-459: `/scripture/range` Ignores the Translation, Unlike `/scripture/chapter`

**Prompted by:** BITB-301 (topic landing pages) had to fetch whole chapters because the range
endpoint cannot be told which translation to use.

## Problem

`GET /api/v1/scripture/chapter/{book}/{chapter}` takes `?translation=<code>` (`api/routes/scripture.py`,
`get_chapter`), but `GET /api/v1/scripture/range/{book}/{chapter}/{start_verse}/{end_verse}`
(`get_verse_range`) has no `translation` parameter: it calls
`ScriptureSearchService.get_verse_range(book, chapter, start_verse, end_verse)` without one, although the
service method already accepts `translation: str | None = None` (`api/scripture/search.py`) and passes it to
`get_verses_in_range`. A range request therefore returns the verse in every loaded translation, ordered by verse number (so translations interleave), and a caller cannot ask for a single one. The topic pages work around this by
requesting the whole chapter (one request per distinct chapter, BITB-301).

## Requirements

1. Add an optional `translation` query parameter to `/range`, not validated, like `/chapter`'s (an unknown code simply yields no rows), passed through to
   the service (which already forwards it to the repository query).
2. Keep the no-parameter behaviour unchanged (existing clients).
3. Regenerate `docs/parity/openapi.json` (parity CI) and add API tests: with `translation=ita1927` only
   Riveduta rows come back; without it the previous behaviour holds; an unknown code behaves as `/chapter` does (no rows, 404).

## Acceptance criteria

- [x] `/range?translation=<code>` returns only that translation's verses
- [x] No-parameter behaviour and existing tests unchanged
- [x] `docs/parity/openapi.json` regenerated; parity CI green

## Follow-ups

- BITB-570: `/range` still serves placeholder text and has no database error handling, unlike `/chapter`.
