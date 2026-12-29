---
id: BITB-532
status: in-progress
priority: P1
kind: fix
milestone: R3
size: S
created: 2026-12-28
prs: [1549]
follow_ups: [BITB-533]
depends_on: [BITB-439, BITB-531]
---

# BITB-532: Privacy Disclosures Match What Is Really Stored — Church Finder Log, iOS Privacy File, Privacy Policy

Found while drafting the App Store Connect App Privacy answers (BITB-088).

## User Story

**As a** person using Vox Quieta, **I want** the privacy policy and the App Store privacy label to say
what really happens to what I type, **so that** I can decide what to share.

## Problem

1. `api/routes/church.py` logged the place typed in the church finder at INFO. Production logs are
   kept for 30 days. Two more lines logged up to 500 characters of the upstream error body, which can
   repeat the place.
2. The privacy policy did not mention the church finder or disciplestoday.org, which receives the place.
3. The policy said device details are not stored, but bug reports from the mobile apps carry them.
4. `PrivacyInfo.xcprivacy` left out chat text (rated and blocked messages are kept up to 30 days) and
   the typed place.
5. The Android app wrote the typed place, and answer text it could not parse, to the log that bug
   reports send (found in review).
6. The policy did not say how to withdraw the permission added by BITB-531 (Guideline 5.1.1(i)).

## Requirements

- No log call in the church route carries the typed place or an upstream body, at any level.
- The Android log carries neither the typed place nor answer text.
- The policy covers points 2, 3 and 6 in all 11 languages; the English text stays canonical.
- `PrivacyInfo.xcprivacy` declares Other User Content (App Functionality, Analytics) and Coarse
  Location (App Functionality), linked, not used for tracking. The answers for App Store Connect are in
  `docs/ios/app-store-compliance.md`.

## Decision

Coarse Location stays declared after the log fix: the place still goes to disciplestoday.org. Its
[privacy policy](https://disciplestoday.org/privacy-policy/) (text supplied by the owner, 2026-12-28) says
collected information is archived "for a period of time", without a limit, and does not mention church
searches.

Not declared, for the owner to review when entering the answers: the session id (a random id that is
reset after an hour without messages and stored only as a hash with chat records), and Sensitive Info
(chats can touch on faith, but Apple's guidance puts free-form text under Other User Content).

Installed Android versions keep the old log line until they are updated.

## Acceptance criteria

- [x] The typed place never appears in a church route log call, on success and on every error path (pytest).
- [x] A failed church search or undecodable reply data on Android logs neither text (JVM tests).
- [x] The policy names disciplestoday.org, the bug report data and the permission setting in all 11
      languages (Vitest).
- [x] The privacy file declares the five types (pytest).
- [ ] iOS CI builds the app with the new privacy file.
- [x] The policy links the privacy page of disciplestoday.org (address given by the owner, 2026-12-28).
- [ ] Owner step: enter the five App Privacy answers in App Store Connect and submit a build made after
      this change, not build 251.
- [ ] Owner step: check the Google Play Data safety form against the church finder and bug report
      disclosures.

## Follow-ups

- BITB-533: the weekly report email quotes feedback comments, which the policy says emails never do.

## Out of scope

Deleting places already in the logs: they expire within 30 days of the deployment.
