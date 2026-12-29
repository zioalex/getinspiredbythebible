---
id: BITB-513
status: done
priority: P1
kind: fix
milestone: R2
size: M
prs: [1522, 1532, 1560]
created: 2026-12-27
follow_ups: [BITB-523, BITB-524, BITB-549]
depends_on: [BITB-502]
---

# BITB-513: The Quote Check Can Overwrite Prayers and Correct Verses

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

- [x] A prayer, a saying or a correct quote of another verse next to a reference is not
      overwritten, with tests in all 11 languages.
- [x] A quote that is an altered version of the cited verse is still replaced.
- [x] A quote that does not match and is not replaced is shown with the real verse beside it.
- [x] Integration tests through `chat()` and `chat_stream()`.
- [x] moved to BITB-549: Owner step: decide whether to run the marker trial (needs an OpenRouter key, about 300 calls).

## Plan (2026-12-28)

Applies to strict pairings with a known verse. Loose pairings stay log-only (BITB-502), and quotes
that match the verse stay untouched. `api/chat/verse_grounding.py` decides, in this order:

1. The quote is faithful to another verse cited in the answer: leave everything as it is.
2. The words around the quote introduce it as a prayer or the user's own words (part of the BITB-502
   guard lists; without any words there, the sentence before counts), or the quote shares too few character sequences with the verse: keep the quote and add the
   real verse after the reference, once per reference and not when the answer already shows the whole verse.
   Reported with the new reason `unrelated`.
3. Otherwise: replace, as today.

Resemblance is the share of the quote's three-character sequences found in the verse, at least 45%
(two-character sequences and 28% when the quote has Han characters).

Feeling and denial words do not count here: "When you feel anxious, Philippians 4:6 says" introduces
the verse. With a reference on each side, a quote now belongs to the one fewer line breaks away
(`_find_adjacent_reference`), so in `John 3:16: "..."` followed by `Romans 8:28: "..."` on a later line
each quote keeps its own.

**Why prayer words as well.** A prayer often repeats the verse's own words ("let me be anxious for
nothing ..."), so resemblance alone would still overwrite it. If a guard word is wrong, the user sees
both texts instead of only the verse.

**Measured 2026-12-28.** Two different verses of the same chapter, 6,000 random pairs per language, reach
the threshold in 0.7% (Korean) to 5.6% (Hindi) of cases, English 4.0%; verses from anywhere in at most
1.1%. The texts were public Bibles, not necessarily the editions we use. Fully reworded quotes score 5
to 64%, the same range as unrelated text, so most of them are now shown beside the real verse instead
of being replaced.

## Known limits

- A correct quote that is very close to the cited verse but belongs to a verse not cited in the
  answer can still be replaced.
- A prayer beside a verse we have no text for is still removed (BITB-523).
- An invented quote that shares little with the verse stays in the answer, next to the real one.
- A Chinese reference straight after a comma or full stop is not found at all (BITB-524).
- A prayer that repeats the verse's words is still overwritten when nothing near it says it is a prayer,
  for example when a heading stands between.
- In a list with the reference below each quote, a quote is paired with the reference above it when that
  one is nearer (`"..."` then two line breaks before its own reference). `main` handled this unusual
  layout; over a grid of 58,212 generated layouts, 48,342 are now paired correctly, 45,570 before.
