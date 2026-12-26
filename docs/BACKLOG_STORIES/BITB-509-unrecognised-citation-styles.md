---
id: BITB-509
status: todo
priority: P2
kind: fix
milestone: R2
size: M
prs: [1522]
created: 2026-12-26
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

- [ ] The three parsers recognise the styles above, with parity tests.
- [ ] `2 Korinther`, `В Галатях` and `فيلبي` parse; a vocalised Arabic reference pairs with its quote.
- [ ] Tests in all 11 languages show existing citation styles still parse.
