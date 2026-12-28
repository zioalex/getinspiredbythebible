---
id: BITB-524
status: todo
priority: P2
kind: fix
milestone: R3
size: S
created: 2026-12-28
depends_on: []
---

# BITB-524: Chinese References Straight After a Comma or Full Stop Are Not Found

**Prompted by:** the independent check of BITB-513.

## Problem

`你好，约翰福音 3:16` and `你并不孤单。腓立比书4:6说` give no reference in the backend parser, while
`在约翰福音 3:16` does. The characters allowed before a book name (`_build_verse_pattern`,
`api/utils/verse_parser.py`) do not include `，` or `。`, and Chinese puts no space after them. Such a
reference is not linked, not looked up, and a quote beside it is never checked. Whether the web and
Android parsers have the same gap has not been checked.

## Acceptance criteria

- [ ] A reference after `，` `。` `；` `：` `、` `！` `？` is found, with tests in Chinese, and in the other
      languages for their own punctuation.
- [ ] Letter-glued starts such as `abcJohn 3:16` stay rejected.
- [ ] Backend, web and Android give the same result, with a parity test in each.
