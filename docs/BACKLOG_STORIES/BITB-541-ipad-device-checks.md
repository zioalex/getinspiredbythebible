---
id: BITB-541
status: todo
priority: P2
kind: feature
milestone: R3
size: S
created: 2026-12-29
prs: [1557]
depends_on: [BITB-428]
---

# BITB-541: Check The iPad App On A Real Device

Follow-up of BITB-428. The owner deferred the iPad checks on 2026-12-29. The R2 build already declares iPad support
and `app-tests` runs on an iPad simulator, but the app has not been tried on a real iPad.

## Acceptance criteria

- [ ] The app installs and runs on an iPad simulator in portrait and landscape; the three layouts (wide, medium,
      compact) are chosen by a unit-tested layout rule.
- [ ] Split View and Slide Over resize without losing the open chat, scroll position or typed text.
- [ ] Owner step: try the build on a real iPad in portrait, landscape, Split View and Slide Over.
- [ ] Owner step: try Return and Shift+Return with a hardware keyboard on iPhone and iPad.
