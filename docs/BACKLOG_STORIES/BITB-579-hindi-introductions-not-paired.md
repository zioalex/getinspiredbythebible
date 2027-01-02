---
id: BITB-579
status: todo
priority: P2
kind: fix
milestone: R3
size: S
created: 2027-01-02
depends_on: []
---

# BITB-579: Hindi Introductions Are Not Paired Strictly With Their Quotation

**Prompted by:** BITB-523.

## Problem

`_QUOTE_INTRO_GAP` in `api/utils/verse_parser.py` describes the words between a reference and its
quotation with `\w`, which does not match Devanagari vowel signs. So
`फिलिप्पियों 4:6 कहता है: "<invented>"` pairs only loosely, and loose pairings are log-only: with the
verse text known, the invented quotation is reported as `fabricated` but not corrected; without it,
nothing happens. An invented Hindi verse ships either way. `_QUOTE_TRAIL_GAP` (quote first, then the
reference) uses `\w` too, so `"…" जैसा फिलिप्पियों 4:6` does not pair at all.

## Requirements

- Hindi introductions and trailing connectors pair strictly, as in the other languages.
- No new wrong overwrites of text that is not the verse.
- This makes the Hindi prayer patterns of BITB-523 reachable.

## Acceptance criteria

- [ ] Regression tests in all 11 languages, including Hindi with vowel signs in the gap.
