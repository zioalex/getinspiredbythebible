---
id: BITB-428
status: todo
priority: icebox
kind: feature
milestone: R2
size: L
created: 2026-12-18
prs: [1443]
follow_ups: []
depends_on: [BITB-087]
---

# BITB-428: iOS App Supports iPad

Owner note (2026-12-18): "Note for future Apple development: support iPad." Not scheduled; the first
iOS release (BITB-087) is iPhone only on purpose.

## Context

- BITB-087 ships an iPhone-only app: `ios/project.yml` sets `TARGETED_DEVICE_FAMILY: "1"` and the
  app declares portrait only (`UISupportedInterfaceOrientations`).
- The first TestFlight upload (2026-12-18) was rejected because App Store Connect treated the build as
  iPad-capable and asked for all four orientations "to support iPad multitasking". The fix for that
  (pin iPhone only, check `UIDeviceFamily` before export) lives in the BITB-087 slice 4 work.
- Supporting iPad is therefore a deliberate change, not a flag flip: layouts, orientations and
  multitasking have to be designed and tested.

## Scope to decide when this story is picked up

- Device family `1,2` (universal) versus iPad-only layout adjustments on an iPhone-first design.
- All four orientations on iPad (Apple requires them for iPad multitasking) or opt out with
  `UIRequiresFullScreen`.
- Adaptive SwiftUI layout for the regular size class: chat, history and settings (split view or
  centred column), the Turnstile `WKWebView` host sheet, keyboard and pointer input.
- App Store listing: iPad screenshots (13-inch is the required size) and the iPad listing text in
  all 11 languages.
- Remove the `check-device-family` guard in `ios-testflight.yml` (or invert it) and update
  `ios/README.md` once iPad is supported.
- CI: `app-tests` in `ios-ci.yml` also runs on an iPad simulator.

## Acceptance criteria

- [ ] The app installs and runs on an iPad (physical or simulator) in portrait and landscape.
- [ ] Multitasking (Split View and Slide Over) works without layout breakage.
- [ ] `TARGETED_DEVICE_FAMILY` is `1,2` and the TestFlight upload passes App Store Connect validation.
- [ ] The CI device-family guard matches the new intent.
- [ ] iPad screenshots and listing text exist for all 11 languages.
