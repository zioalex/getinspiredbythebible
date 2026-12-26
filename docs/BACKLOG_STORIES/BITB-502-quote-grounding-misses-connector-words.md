---
id: BITB-502
status: todo
priority: P1
kind: fix
milestone: R2
size: M
prs: [1514]
created: 2026-12-26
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

## Acceptance criteria

- [ ] A quotation introduced by ordinary connecting words next to a reference is detected, with a
      parametrized test in all 11 languages built from real answer phrasings.
- [ ] Quoted phrases that are not verse text are still left alone, with tests.
- [ ] Integration test through `chat()` / `chat_stream()`: the fit-021 sentence is resolved and
      corrected to the selected translation's Joshua 1:9.
