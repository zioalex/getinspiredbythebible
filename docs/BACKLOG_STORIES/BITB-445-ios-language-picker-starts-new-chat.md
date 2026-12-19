---
id: BITB-445
status: todo
priority: P3
kind: fix
milestone: R2
size: XS
created: 2026-12-19
prs: []
follow_ups: []
depends_on: [BITB-438]
---

# BITB-445: iPhone header language picker should start a new chat

On Android and web a language change opens a new chat (BITB-331). On the iPhone the banner's Switch does
(BITB-438), but the header language picker (`LanguagePickerSheet`) and the Settings language picker change
the language and keep the current thread.

## Acceptance criteria

- [ ] Picking a different language in the header sheet or Settings starts a new chat, as on Android.
- [ ] Picking the language already in use changes nothing.
- [ ] Tests cover both pickers.
