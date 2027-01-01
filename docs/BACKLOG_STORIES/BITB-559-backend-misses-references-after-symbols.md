---
id: BITB-559
status: todo
priority: P3
kind: fix
milestone: R3
size: XS
created: 2026-12-30
depends_on: []
---

# BITB-559: Backend Misses References Glued to Symbols

**Prompted by:** BITB-524.

## Problem

`x|John 3:16` (also with `>` `/` `&` `#` `+` `=` `~` `～` before the book name) gives no reference in
the backend parser, while web (`extractVerseReferences`) and Android (`injectVerseLinks`) link it,
with or without a space before the symbol. With a space the backend finds it too. Checked on all
three on 2026-12-30. The reference is linked on the clients but not looked up or grounded.

The full-stop guard added by BITB-524 (no opening straight after a digit 1-3, so `1.John` is not
the Gospel of John) leaves a related gap. The backend misses `1.约翰福音3:16` and `2.腓立比书4:6` (a
numbered list item) and the second reference in `John 1:1.Romans 8:28`; web finds them. It also now
reads `I.John 1:9` and `1．John 1:9` (fullwidth full stop) as the Gospel of John, as web does,
although they can mean 1 John. Checked on backend and web on 2026-12-30.

## Acceptance criteria

- [ ] The backend finds a reference straight after these symbols, or the story records why one stays
      rejected, with a parity test in each parser.
- [ ] The full-stop cases above give the same result in all three parsers.
- [ ] Letter-, digit- and underscore-glued starts stay rejected in the backend.
