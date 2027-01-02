---
id: BITB-578
status: todo
priority: P2
kind: fix
milestone: R3
size: S
created: 2027-01-02
depends_on: [BITB-523]
---

# BITB-578: A Reference After a Prayer Claims It and the Prayer Is Removed

**Prompted by:** BITB-523.

## Problem

A prayer introduced by one reference can be paired with a different reference that only follows it.
It then counts as attributed to that reference, and under the default
`grounding_unresolved_behavior=strip` it is removed when neither verse has text:

- `With Philippians 4:6 in mind, you could pray: "Lord, I give you my worries about tomorrow"
  Romans 8:28 is also good.`
- `**Philippians 4:6** — you could pray: "Lord, I give you my worries about tomorrow"` followed by a
  blank line and `Romans 8:28 is also good.`

In both, the only pairing is with `Romans 8:28`. Both come from `_find_adjacent_reference` in
`api/utils/verse_parser.py`, by different routes:

- First case: the quote does pair strictly with `Philippians 4:6` (the preceding reference), but a
  following reference on the same line (`breaks_after == 0`) always wins over it.
- Second case: `_QUOTE_INTRO_GAP` rejects `**` and `—`, so there is no preceding reference at all,
  and the later one claims the quote even across the blank line.

## Requirements

- The prayer stays.
- A genuine attribution after a quote (`"…" (Romans 8:28)`, `"…" — Romans 8:28`) still wins.

## Acceptance criteria

- [ ] Tests in all 11 languages for both shapes and for a genuine attribution.
- [ ] Integration tests through `chat()` and `chat_stream()`.
