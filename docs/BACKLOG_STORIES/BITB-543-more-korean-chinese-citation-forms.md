---
id: BITB-543
status: todo
priority: P3
kind: fix
milestone: R3
size: S
created: 2026-12-29
depends_on: []
---

# BITB-543: Recognise More Korean and Chinese Citation Forms

## Problem

BITB-509 added `5장 3절` and `5章3节`. Checked with `extract_all_references` on 2026-12-29, these
still return nothing: `시편 23편 1절`, `诗篇 23篇1节`, `罗马书第5章第3节`, `罗马书五章三节`,
`罗马书 5章3至5节`. These are cut to the first verse: `로마서 5장 3절-5절`, `로마서 5장 3절부터 5절까지`,
`罗马书 5章3节至5节`. How often the model writes these forms has not been measured.

## Acceptance criteria

- [ ] The three parsers read the forms above with the right chapter and verse range, with parity
      cases in `tests/fixtures/verse_reference_corpus.json`.
- [ ] Phrases that are not citations (`로마서 5장 3가지`) still do not match.
