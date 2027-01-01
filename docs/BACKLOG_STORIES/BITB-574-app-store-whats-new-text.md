---
id: BITB-574
status: done
priority: P2
kind: chore
size: S
created: 2027-01-01
prs: [1598]
follow_ups: [BITB-575]
depends_on: [BITB-088]
---

# BITB-574: App Store "What's New in This Version" Text for Every Release

## Problem

App Store Connect needs a *What's New in This Version* text for every update, and nothing produced one. The user
notes in `release-notes/<version>/` go to the web popup, the apps and Google Play. They cannot be pasted as they are:
the 1.65.0 notes say "better read aloud on Android", and App Review can reject text that names other platforms
(Guideline 2.3.10). `ios/fastlane/metadata/en-US/release_notes.txt` still said "First release".

## Decision (owner, 2027-01-01)

"Add App Store notes": each release produces a ready-to-paste text. Pasting it stays manual, in the same step as
*Submit for Review*.

## Acceptance criteria

- [x] `release-notes/<version>/app-store.txt` holds the English text, drafted by the *Draft user release notes*
      workflow with the other notes and shown in its PR.
- [x] `release_notes.py check` requires it from 1.65.0 on and refuses another platform's name.
- [x] The release tag's *iOS TestFlight* run shows the build number and the text on its Summary page.
- [x] 1.65.0 has its text, and the one-off "First release" file is gone.

## Follow-ups

- BITB-575: the notes shown inside the iPhone app can still name Android.

## Out of Scope

- Filling in the field through the App Store Connect API.
