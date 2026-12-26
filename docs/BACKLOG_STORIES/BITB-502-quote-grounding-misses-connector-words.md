---
id: BITB-502
status: in-progress
priority: P1
kind: fix
milestone: R2
size: M
prs: [1514]
created: 2026-12-26
follow_ups: [BITB-503]
depends_on: []
---

# BITB-502: Quote Grounding Misses Quotes Introduced by Words Such as Korean 에서는

## Problem

The `verse_fit` live run of 2026-12-26 (`live-20261226-103028-b86335`, fit-021, Korean) returned
`여호수아 1:9에서는 "나 여호와가 너와 함께 함을 기억하고 모든 민족과 왕의 앞에서 네게 담대함을 주리라"`. That is not
the text of Joshua 1:9, and it reached the saved answer unchanged.

`extract_all_references` finds Joshua 1:9, but `extract_inline_quotes` returns nothing: the words
between the reference and the quotation are not accepted. `_gap_is_adjacent`
(`api/utils/verse_parser.py`) allows separators only, or a short intro ending in a colon or comma
(`_QUOTE_INTRO_GAP`). Checked locally: `여호수아 1:9: "…"` is detected, `여호수아 1:9에서는 "…"` is not.
A quote that is not detected is never compared with the database text.

In the same run, 24 of 51 quoted strings longer than 15 characters were not paired with a
reference, across 12 of 22 answers (en, de, es, ar, ru, zh, hi, ko among them). Some of those are
not verse quotations. Examples of introductions that are missed: `we read, "`,
`steht geschrieben: "`, `se nos dice que "`, `написано: "`, `中所说：“`, `में लिखा है, "`.

## Spec (owner decisions, 2026-12-26)

**Behaviour.** A quotation introduced by connecting words after a reference is compared with the
verse text in the user's translation. On a mismatch it is replaced with the real verse only when the
quote directly follows the reference in the same sentence and is long. Short phrases and uncertain
pairings are left alone. Pairings the checker already finds behave as they do today.

**Non-functional.** All 11 languages; CJK and fullwidth punctuation, Arabic RTL, Devanagari and
German `Johannes 3,16` included. Backend only: the web and Android apps have no quote grounding.
No new database lookups beyond the cited verses.

**Out of scope.** Citation styles the parsers do not recognise at all (BITB-503). Looser matching
for a quote that comes before its reference.

## Acceptance criteria

- [ ] A long quotation introduced by connecting words right after a reference is detected, with a
      parametrized test in all 11 languages built from real answer phrasings.
- [ ] A mismatched one is replaced with the selected translation's verse text; a faithful or partial
      quote is unchanged.
- [ ] Short quoted phrases, a quote in another sentence or list item, and a quote with a second
      reference in between are left unchanged, with tests.
- [ ] Integration test through `chat()` / `chat_stream()`: the fit-021 sentence is resolved and
      corrected to the selected translation's Joshua 1:9.

## Plan

Causes found on the saved answers: markdown bold (`**`) and Devanagari/Arabic combining marks are
not accepted by `_QUOTE_INTRO_GAP`, and it requires a colon or comma at the end.

1. `api/utils/verse_parser.py`: `InlineQuote.loose` (default False). Only when the existing strict
   pairing fails, pair a quote with the closest reference **before** it if the text between them is
   at most 40 characters and has no sentence terminator, newline, semicolon, quote mark or digit,
   and the quoted text is long (at least 30 characters, or 12 when it contains Han characters).
2. `api/chat/verse_grounding.py`: a loose pairing with no canonical text is ignored (never stripped
   or noticed). A mismatched one is replaced like any other.
3. Tests: parser and grounding tests in 11 languages, negatives, and integration through `chat()`
   and `chat_stream()`.

## Follow-ups

- BITB-503: citation styles that are not recognised.
