---
id: BITB-542
status: done
priority: P1
kind: fix
milestone: R2
size: XS
created: 2026-12-29
prs: []
depends_on: []
---

# BITB-542: The Crisis Card Scrolls Out Of View As The Reply Arrives

## Problem

Owner report (2026-12-29, iPhone): a crisis-style message shows the red card, then the app scrolls down to the
generated reply and the card leaves the screen. The view should stay on the card.

## Root cause

The card sits above the answer, inside the same list row. iOS (`ChatScreen.scrollToEnd`) anchored the last row's
bottom on every content change, and the web (`ChatIsland.tsx`) scrolled to the end of the thread. Android scrolls
only when the message count changes, to the top of the row, so it was not changed.

## Fix

A reply with a crisis card rests at its top on iOS and web.

## Acceptance criteria

- [x] On iOS a reply with a crisis card is anchored at its top (unit test).
- [x] On web the view rests on the top of that reply and does not scroll to the end (test).
