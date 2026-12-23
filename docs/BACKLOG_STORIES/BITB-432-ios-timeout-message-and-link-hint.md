---
id: BITB-432
status: todo
priority: P3
kind: fix
milestone: R3
size: XS
created: 2026-12-18
prs: []
follow_ups: []
depends_on: [BITB-429]
---

# BITB-432: iOS Timeout Message and Citation-Link VoiceOver Hint

Two gaps left by the wording alignment (BITB-429 slice P1), found by its verification.

## Problems

- Android shows its own "Request timed out. Please try again." (`error_timeout`) for a timeout. iOS
  maps `URLError.timedOut` to the network-error text (`ChatViewModel.classify`), so a slow server
  looks like a lost connection.
- The "Opens the verse" VoiceOver hint on citation links was removed because Android has no
  equivalent string. VoiceOver still announces the links as links; whether that is clear enough is
  untested.

## Acceptance criteria

- [ ] A timeout shows Android's `error_timeout` text in all 11 languages (reuse the Android strings;
  test through `classify`).
- [ ] Owner step: with VoiceOver on, decide whether citation links need a hint; if yes, author one
  string and put it under BITB-430's review.
