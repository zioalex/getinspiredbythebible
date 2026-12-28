---
id: BITB-522
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-28
---

# BITB-522: The API 24 and API 25 Jobs Fail When the Emulator Hangs While Installing the App

**Prompted by:** PR #1507 (BITB-492), where the API 25 job failed this way.

## Problem

`API 24 Compatibility` and `API 25 Compatibility` in `android-ci.yml` sometimes fail with
`Failed to install-write all apks`. No test ran, so the result says nothing about the app. A red run on
`main` also stops `android-publish.yml` from publishing that commit.

Seen on `main` in runs 50558765918, 51218374022 and 52012897798, and on PR #1507 in run 52193711806.

The job installs the app twice: `installDebug`, then again inside `connectedDebugAndroidTest`. In the last
two of those runs the first install took 3 to 4 seconds. The second hung for 4 min 16 s and failed. In
passing runs that step takes 13 to 20 seconds. Why the emulator hangs is not known.

## Acceptance criteria

- [ ] The device log of a failing run is kept as an artifact, so the cause can be found.
- [ ] A hung install no longer fails the job on its own: for example, one retry of the install, or no
      second install of the same APK. A failing test is never retried.
- [ ] A test fails if the retry could also repeat a failed test.
- [ ] 20 runs in a row on `main` without this failure.
