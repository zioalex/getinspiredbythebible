---
id: BITB-444
status: todo
priority: P2
kind: feature
milestone: R2
size: L
created: 2026-12-19
prs: []
follow_ups: []
depends_on: [BITB-438]
---

# BITB-444: iPhone About Intro, Spotlight Tour and What's New (BITB-429 P4b-2)

Slice P4b-2 of BITB-429.

## Requirements

- About intro sheet once per install (title, body, Continue, Read more to the website About page).
- Spotlight tour on first launch with an empty chat, after the intro: four steps (history, Bible version, language, input), Next/Skip/Done, "Step n of 4", shown once.
- What's New: the TestFlight build bundles the newest `release-notes/<version>/<language>.md` (11 languages, English fallback); shown once per new notes version, never on the same launch as the intro, nothing when empty.
- VoiceOver, Dynamic Type, modal announcements; pure-function tests for the show-once logic; bundling tied to `release-notes/` by a test.

## Acceptance criteria

- [ ] Show-once logic tested; bundled notes complete in 11 languages.
- [ ] macOS CI green; owner compares with Android on the phone.
