---
id: BITB-570
status: todo
priority: P3
kind: chore
size: XS
created: 2027-01-01
depends_on: [BITB-459]
---

# BITB-570: `/scripture/range` Serves Placeholder Text and Has No Database Error Handling

**Prompted by:** BITB-459.

## Problem

`get_chapter` (`api/routes/scripture.py`) drops placeholder verses (empty or only punctuation, such as
`////` in `ita1927`) with `_is_placeholder`, limits the query time, and turns timeouts and database errors
into 504 and 500 responses with a metric. `get_verse_range`, in the same file, does none of this (only the
engine-wide database timeouts apply): it returns
placeholder text as verse text, and a database failure surfaces as an unhandled error.

No web, Android or iOS client calls `/range` (checked by text search, 2027-01-01).

## Acceptance criteria

- [ ] `/range` never returns placeholder verse text
- [ ] A timeout or database error on `/range` is counted in `scripture_fetch_errors_counter` and returns
      the same status codes as `/chapter`
- [ ] A range that holds only placeholder verses returns 502, as `/chapter` does
- [ ] Tests cover both
