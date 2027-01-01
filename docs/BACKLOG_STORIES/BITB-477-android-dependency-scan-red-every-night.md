---
id: BITB-477
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-25
---

# BITB-477: Android Dependency Scan Has Been Red Every Night, So a New CVE Would Go Unnoticed

## Problem

`Android Dependency Check` (`.github/workflows/android-dependency-check.yml`, nightly on `main`) has
no successful run among its last 100 (checked 2026-12-25: 53 failed, 47 cancelled). It is not a
required check, so nobody is told, and a new finding would look the same as the old ones.

The run of 2026-12-24 reports:

- **CVE-2026-53914** (CVSS 9.8) on 42 Kotlin jars. Its description: "In JetBrains Kotlin before 2.4.20
  code execution was possible via unsafe deserialization in the build cache metadata". We build with
  Kotlin 2.2.10 (`android/gradle/libs.versions.toml`).
- **CVE-2020-9493, CVE-2022-23307, CVE-2023-26464** in the log4j 1.2.17 shaded into
  `symbol-processing-aa-embeddable` (KSP, a build tool).

The same log has an NVD database error, `Failed to process CVE-2026-6785 ... Value too long for
column "URL"`; whether it fails the job on its own has not been checked.

The same four were reported on 2026-12-08 and 2026-12-16. The cause of the cancelled runs has not
been checked; the job has a 90-minute limit and downloads the NVD database.

## Decision needed (owner)

Upgrade Kotlin to 2.4.20 or later (with matching KSP, and AGP if needed), or accept the findings as
build-time only with entries in `android/dependency-check-suppressions.xml`, as was done for Gradle
and gRPC. Accepting a CVSS 9.8 finding is the owner's call.

## Acceptance criteria

- [ ] Owner step: choose upgrade or suppression for each finding
- [ ] The cause of the cancelled runs is found and fixed
- [ ] A nightly run on `main` is green
- [ ] Any suppression names the exact jars, so the same CVE in a shipped library still fails the scan

## Notes from BITB-530 (2027-01-01)

- CVE-2026-53914 is also reported on `kotlin-stdlib`, which is on the release classpath, so not every flagged jar is
  build-time only.
- The runs read on 2027-01-01 found no cached NVD database and downloaded it again. Likely cause, not checked:
  `actions/cache` saves only after a successful job, and this job has not succeeded.
