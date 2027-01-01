---
id: BITB-555
status: todo
priority: P3
kind: fix
milestone: R3
size: S
created: 2026-12-29
prs: []
depends_on: [BITB-553]
---

# BITB-555: Android Offers "Find A Church" Once Per Chat

Follow-up of BITB-553 (owner, 2026-12-29: fix iPhone first, then Android in its own story).

## Problem

`ChatViewModel.kt` sets `showChurchFinderInlineCard = state.showChurchFinderInlineCard || (newCount >= 5 &&
!state.showChurchFinderBanner)` after every answer. `dismissChurchFinderBanner()` only clears both flags, so the card
comes back at the next answer from the 5th on. `continueConversation()` sets `interactionCount` to 0, so the banner
comes back at the 3rd answer after "Continue".

## Fix

Apply the iPhone rule from BITB-553: the banner is offered once per chat, after the 3rd answer. Closing it or using
it ends the offer for that chat, also after "Continue". Only "Find a Church" shows the inline card. A new chat offers
it again.

## Acceptance criteria

- [ ] JVM unit tests in `ChatViewModelTest` for: close, then answers 4 to 10; "Continue"; a new chat.
- [ ] Same behaviour as iPhone (BITB-553).
