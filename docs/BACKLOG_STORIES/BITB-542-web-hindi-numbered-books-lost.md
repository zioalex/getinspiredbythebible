---
id: BITB-542
status: todo
priority: P2
kind: fix
milestone: R3
size: S
created: 2026-12-29
depends_on: []
---

# BITB-542: Web Stops Linking Hindi Numbered Books After Book Names Load

## Problem

On the web, `1 शमूएल 3:4` and `1 कुरिन्थियों 13:4` are recognised before
`updateMultiWordNames` runs and not after it (checked with `extractVerseReferences` on
2026-12-29). `/api/v1/scripture/book-names` leaves names that start with a digit out of
`multi_word_names` (`api/routes/scripture.py`), and `getMultiWordAlternation`
(`frontend/src/lib/versePatterns.ts`) then uses the server list instead of the local one, which
held these names. The numbered-book branch excludes Devanagari.

## Acceptance criteria

- [ ] Hindi numbered books are recognised after the server names load, with a test that calls
      `updateMultiWordNames` first.
