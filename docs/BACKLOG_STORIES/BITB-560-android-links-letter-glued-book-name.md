---
id: BITB-560
status: todo
priority: P3
kind: fix
milestone: R3
size: S
created: 2026-12-30
depends_on: []
---

# BITB-560: Android Links a Letter-Glued Book Name

**Prompted by:** BITB-524 (divergence first recorded by BITB-267).

## Problem

Android links `John 3:16` inside `abcJohn 3:16`: its regex has no start boundary and rewinds past the
rejected glued letters. Backend and web reject it. The shared corpus case `letter_glued_abc_john` in
`tests/fixtures/verse_reference_corpus.json` skips Android for this reason. Checked on 2026-12-30.

## Acceptance criteria

- [ ] Android does not link a Latin or Cyrillic book name glued to a preceding letter.
- [ ] The `android` skip is removed from `letter_glued_abc_john`.
- [ ] Chinese and Korean references glued to preceding text are still linked.
