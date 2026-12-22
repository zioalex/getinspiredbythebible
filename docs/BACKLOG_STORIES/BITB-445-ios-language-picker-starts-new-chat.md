---
id: BITB-445
status: done
priority: P3
kind: fix
milestone: R2
size: XS
created: 2026-12-19
prs: [1475]
follow_ups: []
depends_on: [BITB-438]
---

# BITB-445: iPhone header language picker should start a new chat

On Android and web a language change opens a new chat (BITB-331). On the iPhone the banner's Switch does
(BITB-438), but the header language picker (`LanguagePickerSheet`) and the Settings language picker only
changed the language. The `.id(languageCode)` rebuild in `RootView` dropped the visible thread, but the session
id and message count were not rotated and a streaming answer was not cancelled on the old view model.

Both pickers now go through `ChatViewModel.selectLanguage`, which starts a new chat when the language in effect
changes.

## Acceptance criteria

- [x] Picking a different language in the header sheet or Settings starts a new chat, as on Android.
- [x] Picking the language already in use changes nothing.
- [x] Tests cover both pickers.
