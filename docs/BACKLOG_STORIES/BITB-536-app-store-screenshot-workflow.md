---
id: BITB-536
status: done
priority: P2
kind: chore
size: S
created: 2026-12-29
prs: [1552]
follow_ups: []
depends_on: []
---

# BITB-536: Take the App Store Screenshots on GitHub's Macs

App Store Connect needs iPhone and 13" iPad screenshots in exact sizes. The owner works on Linux and has a
4.7" iPhone (750 x 1334, not accepted for the required slot), and no iPad.

## Decisions

- Simulators on a GitHub macOS runner, started by hand, result as a downloadable artifact.
- The real app runs against a mock server with sample conversations; the verses are read from
  `data/bible/kjv.json`. No secrets, no production traffic, no demo code in the shipped app.
- A separate XcodeGen spec (`ios/screenshots.yml`), so normal builds and TestFlight are unaffected.
- English only, like the planned store listing (BITB-088).

## Acceptance criteria

- [x] `ios-screenshots.yml` produces accepted sizes for iPhone (portrait) and 13" iPad (landscape), without
      an alpha channel, and fails otherwise.
- [x] The screenshots show a chat with verse links, the chapter reader, the welcome screen, the language
      list and (iPhone) the conversation list.
- [x] Every quoted verse comes from the Bible file; a test pins it.
- [x] `ios/README.md` explains how to run it and change the content.
