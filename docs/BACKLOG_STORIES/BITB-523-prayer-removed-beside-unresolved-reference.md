---
id: BITB-523
status: todo
priority: P2
kind: fix
milestone: R3
size: S
created: 2026-12-28
depends_on: [BITB-513]
---

# BITB-523: A Prayer Beside a Verse We Have No Text For Is Removed

**Prompted by:** BITB-513.

## Problem

When a cited verse has no text in the user's translation, `grounding_unresolved_behavior` (default
`strip`, BITB-054) removes the quotation next to it, because it cannot be checked. The pairing does not
know whether the quotation is meant as the verse. In `With Philippians 4:6 in mind, you could pray:
"Lord, I give you my worries"`, the prayer disappears. How often this happens is not known.

BITB-513 keeps such prayers when the verse text is known (`introduces_prayer`,
`api/utils/loose_quote_guards.py`). It leaves this case alone, because a kept quotation here cannot be
shown beside the real verse.

## Requirements

- Keep a quotation that the sentence introduces as a prayer or the user's own words, even when the
  verse has no text.
- An invented verse quote beside an unknown verse is still removed.

## Acceptance criteria

- [ ] Tests in all 11 languages for a kept prayer and a removed invented quote.
- [ ] Integration tests through `chat()` and `chat_stream()`.
