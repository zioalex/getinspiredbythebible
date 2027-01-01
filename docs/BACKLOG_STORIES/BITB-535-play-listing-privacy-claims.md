---
id: BITB-535
status: todo
priority: P2
kind: fix
milestone: R3
size: S
created: 2026-12-29
prs: []
follow_ups: []
depends_on: []
---

# BITB-535: The Google Play Listing Claims More Privacy Than the App Gives

Found while making the App Store artwork (BITB-534).

## Problem

1. `android/fastlane/metadata/android/en-US/full_description.txt` says "no personal data stored on our
   servers". Contact messages (with the email address), bug reports and rated or blocked chats are
   stored for up to 30 to 90 days (BITB-532, `docs/ios/app-store-compliance.md`).
2. The feature graphic says "Free, private, no account". "Private" is open to the same objection.
   The website's `/app` page shows the same picture.
3. `android/play_store_assets/feature_graphic_1024x500.png` is an old version of the graphic ("Full
   privacy", empty boxes as icons). The live one is
   `android/fastlane/metadata/android/en-US/images/featureGraphic.png`, identical in content to
   `frontend/public/app-hero.png`.

## Requirements

- The description makes only claims that match the privacy policy.
- The owner decides whether "private" stays in the graphic.
- One current version of the graphic: the old copy is replaced or removed.

## Acceptance criteria

- [ ] The description does not contradict the privacy policy, and a test pins that it does not claim that
      no personal data is stored.
- [ ] Owner step: keep or drop "private" in the graphic (recommended: "Free, no account needed").
- [ ] No outdated copy of the graphic is left in the repository.
- [ ] Owner step: check that the live Google Play listing shows the new text.
