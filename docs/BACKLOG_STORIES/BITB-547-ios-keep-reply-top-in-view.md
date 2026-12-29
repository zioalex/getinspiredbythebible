---
id: BITB-547
status: done
priority: P2
kind: fix
milestone: R2
size: XS
created: 2026-12-29
prs: [1563]
depends_on: []
---

# BITB-547: The iPhone And Web Chats Follow The End Of A Streaming Reply

## Problem

Owner report (2026-12-29): while an answer streams, the chat scrolls to the newest line. It should stay at the top of
the reply so it can be read from the start. Android already does this (it scrolls only when the message count
changes, to the top of the newest message).

## Fix

iOS and web rest the view on the top of the newest reply (owner, 2026-12-29: web should behave the same).

## Acceptance criteria

- [x] iOS: a reply is anchored at its top, a question at its end (unit test of the rule).
- [x] Web: the view rests on the top of a streaming reply and does not scroll to its end (test).
