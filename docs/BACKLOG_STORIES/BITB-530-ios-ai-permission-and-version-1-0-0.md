---
id: BITB-530
status: in-progress
priority: P1
kind: feature
milestone: R3
size: M
created: 2026-12-28
prs: [1546]
follow_ups: []
depends_on: [BITB-087]
---

# BITB-530: iOS App Ready to Submit — AI Permission Before the First Message, and Version 1.0.0

Two gaps found while filling in the App Store Connect listing (BITB-088).

## User Story

**As an** iPhone or iPad user, **I want** to be told which AI services receive my message and to
agree before it is sent, **so that** I decide what happens to something personal.

**As the** maintainer, **I want** the app to carry version 1.0.0, **so that** the build matches the
version entered in App Store Connect.

## Problem

- App Review Guideline 5.1.2(i) asks apps to disclose clearly when personal data is shared with
  third parties, third-party AI included, and to get explicit permission first. The iOS app sends chat text on the first
  tap and only links the privacy policy in Settings.
- `MARKETING_VERSION` is `0.1.0`. The version in App Store Connect must match the build.

## Requirements

- One check in the shared send path covers typed messages, starter questions and follow-up chips.
  Without permission nothing goes to `chat/stream` or `chat/finalize`.
- The first send opens a sheet that names what is sent (the message and the recent messages of the
  chat), who receives it (OpenRouter, Microsoft Azure, OpenAI) and why, and links the privacy policy.
  The names match `frontend/public/legal/privacy-policy.md`.
- **Allow and send** stores the permission and sends the waiting message once. **Not now** or a swipe
  down sends nothing and keeps the text in the input; the next send asks again.
- History, the chapter reader, the church finder and Settings work without permission.
- Settings has a switch that shows the same facts and grants or withdraws the permission.
- The stored permission has a version number. Raise it when a new recipient is added, and
  everyone is asked again.
- 11 languages, right-to-left, Dynamic Type, VoiceOver, iPhone and iPad.
- `MARKETING_VERSION` is `1.0.0` (owner decision, 2026-12-28).

## Acceptance Criteria

- [ ] A send, a starter question and a follow-up chip without permission make no request and show
      the sheet (unit tests).
- [ ] Allow sends the waiting message exactly once and is remembered across launches; Not now
      sends nothing, keeps the text and asks again (unit tests).
- [ ] Withdrawing in Settings makes the next send ask again and stops the `chat/finalize` retry
      (unit tests).
- [ ] A permission stored for an older disclosure version does not count (unit test).
- [ ] The strings exist in all 11 languages and name all three providers (generator tests).
- [ ] The built app reports a version of at least 1.0.0 (unit test on the Info.plist).
- [ ] iOS CI green on iPhone and iPad simulators.
- [ ] Owner step: on a TestFlight build, send a first message, choose Not now, then Allow, then
      withdraw in Settings; repeat in Arabic and at the largest text size.
- [ ] Owner step: in App Store Connect, enter version 1.0.0 and pick the 1.0.0 build.

## Decisions

- **Asked at the first message, not at launch** (owner, 2026-12-28): people can look around first.
- **Existing TestFlight testers are asked too**: they never gave this permission.
- **1.0.0, not the release-please version.** BITB-088 still plans to read the version from
  `.release-please-manifest.json` (1.64.0 today). That stays possible: it is higher than 1.0.0.

## Out of Scope

- The store listing files, the publish pipeline and the review notes (BITB-088).
- The same screen on Android and the web: this is an Apple rule.
- Native-speaker review of the new strings (BITB-430 covers all iOS-only strings).
