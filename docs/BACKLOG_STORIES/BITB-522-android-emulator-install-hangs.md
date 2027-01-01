---
id: BITB-522
status: in-progress
priority: P2
kind: chore
size: S
created: 2026-12-28
prs: [1562]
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

- [x] The device log of a failing run is kept as an artifact, so the cause can be found.
- [x] A hung install no longer fails the job on its own: for example, one retry of the install, or no
      second install of the same APK. A failing test is never retried.
- [x] A test fails if the retry could also repeat a failed test.
- [ ] 20 runs in a row on `main` without this failure.

## What was done

- PR #1533 failed the same way on four commits on 2026-12-29 (runs 52426125637, 52430948672, 52477229283,
  52478218790), 4 of 8 runs against 0 of 8 on `main` in the same hours. Why it was more frequent there is not known.
- In every run looked at, the first install took 2 to 15 seconds and only the second one, over the running app, hung.
- Both APKs are now built before the emulator starts. `scripts/android_api_compat.sh` installs each one once, starts
  the app and runs the test once with `am instrument`, so the second install is gone.
- An install that reaches 120 seconds is tried once more and leaves a warning. A refused install, a failed start and a
  failed test are never repeated (`scripts/test_android_api_compat.py`).
- The device log is uploaded on every run (`device-log-api-24`, `device-log-api-25`), with the device state at a hang.
  The job log shows native crashes, and the end of the device log when an install hung or the check failed.
- First run on API 24 (job 162366884421): the test APK installed (`Success`), then `Segmentation fault` was printed and
  the job passed. Which process crashed, and whether that is what hung before, is not known.

`Instrumented UI Tests` (API 29) still uses `connectedDebugAndroidTest`: it installs the app once and has not shown this
failure.
