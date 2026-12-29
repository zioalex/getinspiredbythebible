---
id: BITB-446
status: done
priority: P1
kind: fix
milestone: R2
size: S
created: 2026-12-19
prs: [1453, 1554]
follow_ups: []
depends_on: [BITB-437]
---

# BITB-446: iPhone Header Overflow Button Does Nothing and the Verse Trailer Shows in Answers

Found by the owner on the P4a build (BITB-437), on a small iPhone.

## Problems

- The header has five buttons (history, related verses, Bible version, language, new chat). On a narrow
  screen the system folds the last ones into a "..." overflow button. Pressing it shows nothing, so
  "new chat" is unreachable from the header, and the "Vox Quieta" title disappears.
- A finished answer ends with the raw machine trailer `<!-- VERSES: ... -->`. The web and Android render
  markdown, where an HTML comment is invisible; the iPhone shows the text as it is.

## Requirements

- The header buttons are laid out so the system cannot fold them: one trailing item that holds all the
  buttons, sized to fit the smallest supported iPhone width, and the title stays visible at normal text sizes.
- The answer trailer (`<!-- VERSES: ... -->`, `<!-- FOLLOWUPS: ... -->`, also a half-received one while
  streaming) is never shown in a bubble, in copied text or in VoiceOver; citations earlier in the text keep working.

## Acceptance criteria

- [x] Trailer hidden at display time, tested with the variants and all 11 languages' book names.
- [x] Header buttons live in one trailing item; item list pinned by a test.
- [x] macOS CI green.
- [x] Owner step: also check the header at one large accessibility text size and, if possible, on an iOS 26 device. (owner confirmed 2026-12-29)
- [x] Owner step: check the header on the small iPhone (all five buttons work, title visible) and an answer with no trailer text. (owner confirmed 2026-12-29)

Checked 2026-12-23: iOS CI and these tests are green on `main` at 5b4d696 ([run 51134235778](https://github.com/zioalex/getinspiredbythebible/actions/runs/51134235778)).
