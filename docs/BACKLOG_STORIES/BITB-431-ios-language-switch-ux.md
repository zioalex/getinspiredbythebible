---
id: BITB-431
status: todo
priority: P3
kind: fix
milestone: R2
size: S
created: 2026-12-18
prs: []
follow_ups: []
depends_on: [BITB-429]
---

# BITB-431: iOS Language Switch Closes Settings and Leaves a Stream Running

Found by the slice P1 verification (2026-12-18), not yet seen on a device. Picking a language in
Settings applies `.id(languageCode)` to `RootView`, which rebuilds the whole tree so every string
and the layout direction refresh.

## Problems

- The rebuild dismisses the Settings sheet the moment a language is picked and resets the chat
  view's in-memory state (history is stored, so it survives; a new chat starts, as on web/Android
  per BITB-331).
- An answer that is still streaming keeps running because `ChatViewModel`'s `currentTask` is not
  cancelled when the tree is rebuilt.
- With the device in one language and the app in Arabic (or the reverse), UIKit-backed parts
  (navigation bar, back swipe, alerts) follow the device language while SwiftUI follows the app
  language, so direction can be mixed.

## Note (BITB-445)

The stream-cancel half is fixed by BITB-445: a language change from either picker now starts a new chat, which
cancels the running stream and keeps its partial text in the old conversation. Settings closing on the rebuild and
the mixed-direction question are still open.

## Acceptance criteria

- [ ] Switching language keeps Settings open (or closes it deliberately and says so) and cancels a
  running stream cleanly.
- [ ] Decision recorded on mixed direction: accept, or force the whole interface direction.
- [ ] Owner step: check the behaviour on the phone with Arabic selected inside an English device.
