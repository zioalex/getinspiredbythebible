---
id: BITB-524
status: done
priority: P2
kind: fix
milestone: R3
size: S
created: 2026-12-28
prs: [1578]
follow_ups: [BITB-559, BITB-560, BITB-561]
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

## Finding per platform

Web and Android already found these references; only the backend missed them, and also after ASCII
`, . ; : ! ?` and `…`. No web or Android production code changed.

## Fix

- The backend accepts Chinese/fullwidth punctuation and ASCII `, ; : ! ?` before a book name. The
  full stop is digit-guarded like the hyphen, so `1.John 1:9` is not read as the Gospel of John.
- Quote pairing is unchanged: it still does not see the newly found references. So they are looked
  up and linked, but a quote beside one is not checked yet. Three attempts to pair them made some
  layouts rewrite a quote with another verse's text (moved to BITB-561).

## Acceptance criteria

- [x] A reference after `，` `。` `；` `：` `、` `！` `？` is found, with tests in Chinese, and in the other
      languages for their own punctuation.
- [x] Letter-glued starts such as `abcJohn 3:16` stay rejected (backend and web). Android already
      linked `John` there before this story (corpus case `letter_glued_abc_john`): moved to BITB-560.
- [x] Backend, web and Android find a reference after the punctuation marks listed in
      `verse_grammar.json`, with a parity test in each. The digit-guarded full stop and other
      differences: moved to BITB-559 and BITB-560.

## Follow-ups

- BITB-559: the backend misses references after `|` `>` `/` `&` `#` `+` `=` `~` `～`, and after a
  full stop that follows a digit 1-3, which web links.
- BITB-560: Android links the letter-glued `abcJohn 3:16`.
- BITB-561: check the quote beside a reference that follows punctuation.
