---
id: BITB-428
status: in-progress
priority: P1
kind: feature
milestone: R2
size: L
created: 2026-12-18
prs: [1443, 1461, 1462, 1557]
follow_ups: [BITB-457, BITB-541]
depends_on: [BITB-087]
---

# BITB-428: iOS App Supports iPad

Owner note (2026-12-18): "Note for future Apple development: support iPad." Scheduled 2026-12-20 (P1, R2); the first
iOS release (BITB-087) is iPhone only on purpose.

## Context

- BITB-087 ships an iPhone-only app: `ios/project.yml` sets `TARGETED_DEVICE_FAMILY: "1"` and the
  app declares portrait only (`UISupportedInterfaceOrientations`).
- The first TestFlight upload (2026-12-18) was rejected because App Store Connect treated the build as
  iPad-capable and asked for all four orientations "to support iPad multitasking". The fix for that
  (pin iPhone only, check `UIDeviceFamily` before export) lives in the BITB-087 slice 4 work.
- Supporting iPad is therefore a deliberate change, not a flag flip: layouts, orientations and
  multitasking have to be designed and tested.

## Decisions (owner, 2026-12-20)

- **Layout: three panes (mock-up option C).** Conversation list (sidebar), chat, and a verse reader pane.
  Tapping a verse link in an answer opens the chapter in the reader pane beside the conversation instead of
  a sheet.
- **Adaptive.** The layout follows the window size, not the device: wide (regular width, iPad landscape or
  a wide Split View) shows all three panes; medium (iPad portrait, or a half-width window) shows the
  sidebar and the chat, with the reader as a sheet; compact (iPhone, Slide Over, a narrow window) keeps
  today's single-screen iPhone layout. Window resizing re-flows without losing the open chat, scroll
  position or typed text.
- **Orientations and multitasking:** all four orientations, Split View and Slide Over.
  `UIRequiresFullScreen` stays off.
- **Device family:** `TARGETED_DEVICE_FAMILY` becomes `1,2` (universal). iPhone behaviour must not change.
- **CI:** `app-tests` in `ios-ci.yml` also runs on an iPad simulator; the TestFlight device-family guard
  is inverted (the archive must declare iPad support and all four orientations).

## Requirements

- iPad (any size, 11 to 13 inch) in portrait and landscape: the three-pane layout above; sidebar can be
  collapsed; the open pane widths are comfortable (chat column capped at a readable width).
- The sidebar holds the history list, New chat, search if history has one, and the Settings entry
  (Settings, language, translation and church finder stay popovers or sheets on iPad).
- A verse link, a Verses panel entry or a "read the chapter" action fills the reader pane in wide mode;
  in medium and compact mode it is the sheet it is today. The reader pane keeps the current chapter,
  previous and next chapter and the translation picker.
- Listen, copy, share, follow-up chips, the church banner, the tour and What's New work in all modes.
  The spotlight tour must find its targets in the sidebar layout (or skip a target that is not on
  screen).
- Keyboard: Return sends, Shift+Return inserts a line break, Cmd+N starts a new chat (hardware keyboard).
  Pointer hover states are polish and out of scope.
- Non-functional: all 11 languages incl. Arabic right-to-left (sidebar and reader swap sides); Dynamic
  Type up to the largest accessibility size; VoiceOver reads the panes in order (sidebar, chat,
  reader) with landmarks; no hard-coded widths or device idioms (use size classes and available width).

## Out of scope

- App Store iPad screenshots and listing text (owner task, tracked at release, BITB-088).
- Hover effects and trackpad polish.
- Stage Manager window-size tuning beyond what size classes give for free.

## Acceptance criteria

- [ ] moved to BITB-541: The app installs and runs on an iPad simulator in portrait and landscape; the three layouts
      (wide, medium, compact) are chosen by a unit-tested layout rule.
- [x] A verse link opens in the reader pane in wide mode and as a sheet in medium and compact mode.
- [ ] moved to BITB-541: Split View and Slide Over resize without losing the open chat, scroll position or typed text.
- [x] `TARGETED_DEVICE_FAMILY` is `1,2`; the archive declares four orientations; the CI guard checks that
      iPad is declared. (`project.yml` and `check-device-family` are covered by `scripts/test_ios_testflight.py`;
      `InfoPlistTests` reads the built plist on the simulators.)
- [x] `app-tests` runs on an iPad simulator and on an iPhone simulator. (`scripts/test_ios_pick_simulator.py`
      checks the job; one build, two test runs.)
- [x] iPhone layout and behaviour are unchanged (existing tests pass).
- [x] Arabic right-to-left, largest Dynamic Type and VoiceOver order covered by tests where testable.
- [ ] Owner step: moved to BITB-541: try the build on a real iPad in portrait, landscape, Split View and Slide Over.
- [x] Owner step: stream an answer on an iPhone and confirm the list still follows the end. (Confirmed 2026-12-29;
      the owner then asked for the reply to stay at its top instead, BITB-547.)
- [ ] Owner step: moved to BITB-541: try Return and Shift+Return with a hardware keyboard on iPhone and iPad.
- [ ] Owner step (moved to BITB-088): iPad screenshots and listing text for all 11 languages.

Checked 2026-12-23: iOS CI and these tests are green on `main` at 5b4d696 ([run 51134235778](https://github.com/zioalex/getinspiredbythebible/actions/runs/51134235778)).

## Implementation notes (build, 2026-12-20)

- **Layout rule** (`AdaptiveLayout.swift`, pure and unit-tested): a compact size class is always compact;
  otherwise width under 600 pt is compact, 600 up to 1060 is medium, 1060 and up is wide (700 and 1280 at an
  accessibility text size). 1060 sits between the widest portrait window (1024 to 1032) and the narrowest landscape
  current landscape one (1080, the 10.2 inch iPad), so only the 9.7 inch iPad in landscape gets the medium layout. The first frame
  (width 0) gets medium for a regular size class.
- **State** lives in `ChatShellModel`, created once per language subtree. Every sheet, the tour overlay and the
  speech lifecycle hang on the container above the layout switch, so a reflow loses nothing. The message list
  restores its scroll position from the id of the message at the top.
- **Reflow rules**: entering wide with a verse sheet open moves its chapter into the reader pane; leaving wide hides
  the pane and keeps its chapter model. Entering a sidebar layout closes the history sheet.
- **Previous and next chapter** exist in the reader pane only; the sheet is unchanged. A next chapter past the end
  shows the existing retry state until chapter counts exist (BITB-435).
- **Keyboard**: Return sends, Shift+Return inserts a line break (`onKeyPress` on the message field), Cmd+N starts a
  new chat.
- Deleting the open conversation from the sidebar leaves the chat open, as the history sheet does today.
- Pane labels, the reader's empty state and the sidebar toggle labels are machine-drafted in 10 languages
  (review under BITB-430).

## Follow-ups

- BITB-457: deleting the open conversation from the sidebar (and the iPhone history sheet) should start a new chat.
- BITB-435 (existing): chapter counts and previous/next on the iPhone sheet and other clients.
- BITB-430 (existing): native review of the machine-drafted iPad strings.

## Deferred (owner, 2026-12-29)

The iPad device checks moved to BITB-541.
