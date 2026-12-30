---
id: BITB-544
status: done
priority: P2
kind: fix
milestone: R3
size: S
created: 2026-12-29
prs: [1579]
depends_on: []
follow_ups: [BITB-562]
---

# BITB-544: Web Stops Linking Hindi Numbered Books After Book Names Load

## Problem

On the web, `1 शमूएल 3:4` and `1 कुरिन्थियों 13:4` are recognised before
`updateMultiWordNames` runs and not after it (checked with `extractVerseReferences` on
2026-12-29). `/api/v1/scripture/book-names` leaves names that start with a digit out of
`multi_word_names` (`api/routes/scripture.py`), and `getMultiWordAlternation`
(`frontend/src/lib/versePatterns.ts`) then uses the server list instead of the local one, which
held these names. The numbered-book branch excludes Devanagari.

## Acceptance criteria

- [x] Hindi numbered books are recognised after the server names load, with a test that calls
      `updateMultiWordNames` first.

## Resolution

The web now adds the server names to the bundled ones instead of replacing them. The same
replacement also lost the bundled-only Russian name `песни песней`, and an empty server list
dropped most multi-word names; both are fixed on the web. Backend and Android need no change
for Hindi numbered books (backend parser run; Android checked by reading).
