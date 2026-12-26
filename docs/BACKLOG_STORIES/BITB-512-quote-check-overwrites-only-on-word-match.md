---
id: BITB-512
status: todo
priority: P1
kind: fix
milestone: R2
size: M
prs: [1522]
created: 2026-12-27
depends_on: [BITB-502]
---

# BITB-512: The Quote Check Can Overwrite Prayers and Correct Verses

## Problem

The quote check already in production pairs a quotation with a reference when any words of up to
30 characters ending in a colon or comma sit between them (`_QUOTE_INTRO_GAP`,
`api/utils/verse_parser.py`). A mismatch is then replaced with that verse's text. Reproduced on
`main` (`ground_response`), 2026-12-27:

- in: `With Philippians 4:6 in mind, you could pray: "Lord, I give you my worries about tomorrow and ask for your peace."`
- out: the prayer is replaced by the text of Philippians 4:6.

How often this happens to users is unknown. The "Scripture fidelity issue corrected" warnings in
production logs hold both texts and can show it.

## Proposed direction

From an analysis made during BITB-502 (measured on 22 live answers and synthetic sentences):

1. Replace a quote only when its words resemble the verse cited nearby (about 45% shared
   three-character sequences; two characters and about 28% for Chinese). One rule for all 11
   languages, no word lists.
2. Ship it together with showing the real verse beside a quote that does not match. On its own,
   step 1 stops correcting fully invented quotes, some of which are corrected today.
3. Later, trial letting the model emit a marker (`[[V3]]`) that the server fills from the database.

The thresholds need tests against more than the one-topic sample before they are relied on.

## Acceptance criteria

- [ ] A prayer, a saying or a correct quote of another verse next to a reference is not
      overwritten, with tests in all 11 languages.
- [ ] A quote that is an altered version of the cited verse is still replaced.
- [ ] A quote that does not match and is not replaced is shown with the real verse beside it.
- [ ] Integration tests through `chat()` and `chat_stream()`.
- [ ] Owner step: decide whether to run the marker trial (needs an OpenRouter key, about 300 calls).
