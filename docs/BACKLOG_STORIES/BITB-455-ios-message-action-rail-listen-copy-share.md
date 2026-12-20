---
id: BITB-455
status: in-progress
priority: P1
kind: feature
milestone: R2
size: M
created: 2026-12-20
prs: [1460]
follow_ups: [BITB-456]
depends_on: [BITB-429]
---

# BITB-455: iPhone Answers Have No Listen, Copy And Share Buttons

Owner report on TestFlight: the iPhone shows no per-message tool bar. Android shows a vertical rail beside every
finished assistant answer (BITB-205, BITB-119) with Listen / Pause / Resume, Copy and Share.

## Requirements

- A rail of three buttons beside each finished assistant answer (not while streaming, not on user messages).
- Listen reads the answer aloud with the system speech engine in the answer's language, and toggles
  speak / pause / resume. Only one answer speaks at a time. Speech stops when the chat is left or cleared.
- Copy puts the answer text on the pasteboard (no `**` markers, no VERSES trailer) and confirms it.
- Share opens the share sheet with the same prefix and `Q:` question text Android builds.
- Accessible names and state text in all 11 languages, 44 pt touch targets, VoiceOver and Dynamic Type safe.

## Acceptance criteria

- [x] Rail shows on finished assistant answers only, in all 11 languages (unit tests).
- [x] Listen state machine idle / speaking / paused behaves like Android (unit tests with a fake speech engine).
- [x] Copy and share text carry no markers or trailer (unit tests).
- [x] Strings come from Android's map where one exists.
- [ ] Owner step: try listen, copy and share on TestFlight, including Arabic and Chinese voices.
