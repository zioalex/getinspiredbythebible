---
id: BITB-502
status: done
priority: P1
kind: fix
milestone: R2
size: M
prs: [1514, 1522, 1560]
created: 2026-12-26
follow_ups: [BITB-509, BITB-513, BITB-548]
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

**Behaviour: log-only (owner decision 2026-12-26).** A quotation introduced by connecting words
after a reference is compared with the verse text in the user's translation. A mismatch is counted
(`chat.verse_grounding.loose_mismatches`) and logged; the answer is never changed. Only long quotes
that follow the reference in the same sentence are compared. Short phrases and uncertain pairings
are ignored. Pairings the checker already finds behave as they do today.

This replaces the earlier decision to rewrite such quotes: two checks found that a correct quote
could be overwritten with the wrong verse.

**Word guards (chosen by the owner, 2026-12-26).** A loose pairing is skipped when a negation,
prayer, saying-of-the-user or feeling word introduces the quote. They reduce but do not remove
the risk of pairing a non-verse quote.

**Non-functional.** All 11 languages; CJK and fullwidth punctuation, Arabic RTL, Devanagari and
German `Johannes 3,16` included. Backend only: the web and Android apps have no quote grounding.
No new database lookups beyond the cited verses.

**Out of scope.** Citation styles the parsers do not recognise at all (BITB-509). Looser matching
for a quote that comes before its reference.

## Acceptance criteria

- [x] A long quotation introduced by connecting words right after a reference is detected, with a
      parametrized test in all 11 languages built from real answer phrasings.
- [x] A mismatch with the selected translation's verse is counted and logged, and the answer is
      not changed (streaming and non-streaming), with a test in all 11 languages; a faithful or
      partial quote is not reported.
- [x] Short quoted phrases, a quote in another sentence or list item, and a quote with a second
      reference in between are left unchanged, with tests.
- [x] Integration test through `chat()` / `chat_stream()`: the fit-021 sentence is compared with
      the selected translation's Joshua 1:9, counted, and returned unchanged.
- [x] moved to BITB-548: Owner step: decide on replacement after reviewing the logged mismatches and the
      alternative-solutions analysis.

## Plan

Causes found on the saved answers: markdown bold (`**`) and Devanagari/Arabic combining marks are
not accepted by `_QUOTE_INTRO_GAP`, and it requires a colon or comma at the end.

1. `api/utils/verse_parser.py`: `InlineQuote.loose` (default False). Only when the existing strict
   pairing fails, pair a quote with the closest reference **before** it if the text between them is
   at most 40 characters and has no sentence terminator, newline, semicolon, quote mark or digit,
   and the quoted text is long (at least 30 characters, or 12 when it contains Han characters).
2. `api/chat/verse_grounding.py`: a loose pairing with no canonical text is ignored (never stripped
   or noticed). A mismatched one is reported with `applied=False` and never edits the text.
3. Tests: parser and grounding tests in 11 languages, negatives, and integration through `chat()`
   and `chat_stream()`.

## Known gaps before any replace mode

- Partial later citations (`Rom. 8:28`, `Romans 8`, `8장 28절`) are not recognised, so a correct
  quote of the later verse is paired with the earlier reference and logged as a mismatch.
- A numbered book is blocked when its author is named: `In 1 Peter 5:7, Peter tells us "…"` is
  not paired, because `Peter` reads as another book.
- Word-guard stems collide across languages (the Italian `sent…` stem also matches `sentido`).
- The Arabic guard `تقول ل` can also match a citation form (the verse "says to").
- Separately, the unchanged strict rule can bind a quote to a later reference.

## Visibility spec (owner decisions, 2026-12-26)

Added to the same PR. Loose mismatch **counts** per day, language, book and reason are stored in a
new table (no answer or quote text) and shown in the weekly report email, always, with a note on
where to read examples. The performance workbook gets a panel for the metric and the example logs.
No setting to switch it off.

- [x] Each log-only mismatch adds to the daily count, streaming and non-streaming, without slowing
      or breaking the answer when the write fails.
- [x] The weekly email (text and HTML) shows the counts and the note; a missing table does not break
      the report.
- [x] The workbook shows the metric and the example log lines.

## Follow-ups

- BITB-509: citation styles that are not recognised.
- BITB-513: the live quote check can overwrite prayers and correct verses.
