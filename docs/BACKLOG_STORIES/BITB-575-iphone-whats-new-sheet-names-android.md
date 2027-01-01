---
id: BITB-575
status: todo
priority: P3
kind: fix
milestone: R3
size: S
created: 2027-01-01
prs: []
depends_on: [BITB-574]
---

# BITB-575: The iPhone What's New Sheet Can Announce Android-Only Changes

## Problem

The iPhone app bundles the same `release-notes/<version>/<locale>.md` as the web and Android
(`scripts/generate_ios_whats_new.py`). The 1.65.0 notes include "better read aloud on Android", so iPhone users read
about a change they do not get, and App Review can object to another platform's name inside the app (Guideline
2.3.10). BITB-574 fixed only the App Store Connect text, which is English only.

## Options (owner decision needed)

1. The shared notes never name a platform; platform-only changes are left out of them.
2. A line can be marked for one platform, and each app's generator drops the lines that are not for it.

## Acceptance criteria

- [ ] The owner picks an option.
- [ ] The iPhone sheet never names Android or Google Play, in all 11 languages (the name is written in other
      scripts in Arabic, Hindi, Chinese and Korean), with a test.
