---
id: BITB-545
status: todo
priority: P3
kind: fix
milestone: R3
size: S
created: 2026-12-29
depends_on: []
---

# BITB-545: Android Does Not Link a Citation in Square Brackets

## Problem

`injectVerseLinks` (`ChatMessageItem.kt`) leaves a match preceded by `[` unchanged, taking it for
the text of an existing markdown link. A plain `[Salmo 23:1]` or `[Jean 3:16]` is therefore not
linked. The backend and web recognise both.

## Acceptance criteria

- [ ] A bracketed citation that is not a markdown link is linked, and existing links stay
      unchanged, with tests.
