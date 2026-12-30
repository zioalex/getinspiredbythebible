---
id: BITB-565
status: in-review
priority: P2
kind: fix
milestone: R3
size: S
created: 2026-12-30
prs: [1584]
---

# BITB-565: Privacy Policy States the IP Address Rule and That Firebase Is Android Only

## Problem

Found while checking the App Store listing text against `https://voxquieta.org/en/privacy` (owner, 2026-12-30):

- The policy says IP addresses are not stored with blocked-message and retrieval-quality records, but is silent on
  feedback, contact form messages and bug reports. The code stores no IP address for them
  (`api/feedback/models.py` has no such column; the contact user agent is no longer stored, BITB-329).
- The *Data collected automatically* section and the third-party table list Firebase Crashlytics and Analytics
  without saying where they run. Only the Android app uses Firebase; the iOS project has none and the website does not
  load it. An iPhone reader of the policy would assume otherwise.
- The iOS bug report goes through the same contact endpoint (`subject: bug`) and carries the answers, the email,
  app version, iOS version, device model, app language and a short log, retained 90 days
  (`api/feedback/retention.py`). That matches the policy as written; no change needed there.

## Requirements

- [x] All 11 languages gain one bullet in the retention list: no IP address is stored with feedback, contact form
      messages or bug reports.
- [x] All 11 languages say Firebase is used in the Android app only (a paragraph after the two Firebase bullets, the
      two table rows, and the crash-report retention bullet).
- [x] `lastUpdated` and the visible "last updated" date move to 2026-12-30 in every language.
- [x] `frontend/src/test/legal-pages.test.tsx` pins both statements in every language (44 of the new and changed
      tests fail on the old text).

## Acceptance criteria

- [x] `npx vitest run src/test/legal-pages.test.tsx` passes (320 tests).
- [x] Prettier is clean for the changed policy files and the test.
- [ ] Owner step: the other-language texts are machine translations; have a native reader skim the new bullet and
      paragraph if any language matters for your audience (the files already carry the AI-translation notice).
