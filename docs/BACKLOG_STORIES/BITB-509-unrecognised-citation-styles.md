---
id: BITB-509
status: done
priority: P2
kind: fix
milestone: R2
size: M
prs: [1522, 1561]
created: 2026-12-26
follow_ups: [BITB-543, BITB-544, BITB-545]
depends_on: []
---

# BITB-509: Recognise Korean 장/절, Hindi प्सल्म and Chinese 章节 Citations

## Problem

Answers from the `verse_fit` live run of 2026-12-26 cite verses in styles
`extract_all_references` (`api/utils/verse_parser.py`) does not recognise. Checked locally, each of
these returns nothing: `로마서 5장 3-5절`, `로마서 12장 12절`, `2코린토서 7장 4절`, `प्सल्म 31:7`,
`罗马书 5章3节`. Such a citation is not linked, not listed as cited and its quote is not checked.

Also found while checking BITB-502: the Russian `В Галатях` form.

Found while planning BITB-502, same method: German `2 Korinther 1,4` (only `2. Korinther` parses)
and Arabic `فيلبي 2:27` (the registry spells it `فيليبي`) also return nothing. Also,
`_find_adjacent_reference` does not strip Arabic diacritics the way `extract_all_references` does,
so a vocalised reference next to a quote is not paired.

The web (`frontend/src/lib/versePatterns.ts`) and Android (`ChatMessageItem.kt`) parsers were not
checked for these styles.

## Acceptance criteria

- [x] The three parsers recognise the styles above, with parity tests.
- [x] `2 Korinther`, `В Галатях` and `فيلبي` parse; a vocalised Arabic reference pairs with its quote.
- [x] Tests in all 11 languages show existing citation styles still parse.

## Implemented

- A chapter marker (`장`, `章`) separates chapter and verse only when a verse marker (`절`, `节`, `節`)
  follows the verse number or range, so `5장 3가지` is not a citation. The markers live in
  `tests/fixtures/verse_grammar.json`.
- Book-name variants are in `api/utils/translation_registry.py` and
  `tests/fixtures/localized_book_map.json`: `प्सल्म`, `1코린토서`, `2코린토서`, German numbered books
  without the dot, `فيلبي`, `Галатях`.
- `아가`, `애가`, `미가` and `요나` are read only at the start of a Hangul word, so `나아가 5장 3절`
  is not Song of Solomon.
- A spaced or `~` range (`3 - 5절`, `3~5절`) keeps its end verse. A spaced `~` is a range only
  when `절` or `节` closes it.
- Chapter markers and ranges never cross a line.
- Android also reads `4 Mose` and `5 Mose`.
- Quote pairing ignores Arabic diacritics and keeps offsets into the original text.
- Parity is held by `tests/fixtures/verse_reference_corpus.json` (all three parsers).

## Follow-ups

- BITB-543: more Korean and Chinese forms (편/篇, 第…章第…节, ranges with repeated markers).
- BITB-544: web loses Hindi numbered books once the server book names load.
- BITB-545: Android does not link a citation in square brackets.
