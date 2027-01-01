---
id: BITB-551
status: todo
priority: P3
kind: fix
milestone: R3
size: XS
created: 2026-12-29
prs: []
depends_on: [BITB-547]
---

# BITB-551: Android Moves The Chat Back When The Suggestion Chips Arrive

Follow-up of BITB-547. `ChatScreen.kt` scrolls to the newest message when `followUps` changes, even if the user has
scrolled while the reply was streaming. iOS and web leave the view alone then.

## Acceptance criteria

- [ ] After the user scrolls during a reply, the suggestion chips arriving do not move the view.
