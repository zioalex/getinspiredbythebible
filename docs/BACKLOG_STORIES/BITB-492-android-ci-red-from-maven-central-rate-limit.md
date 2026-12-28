---
id: BITB-492
status: done
priority: P1
kind: chore
size: S
created: 2026-12-26
prs: [1507, 1548]
follow_ups: [BITB-493, BITB-522, BITB-530]
---

# BITB-492: Android CI Goes Red When Maven Central Rate-Limits the Runner

## Problem

11 of the last 60 `Android CI` runs up to 2026-12-26 failed, 10 of them on `main`. Nine of the 11 are
failed downloads and not code: `android-publish.yml` refuses to publish a commit whose Android CI
failed, so they can also hold up a release.

- Five runs (lint, API 24, API 25, instrumented tests): Gradle got `429 Too Many Requests` from Maven
  Central for `hilt-android-testing`.
- Four runs (unit tests): Robolectric could not download its Android jars, so 70 to 72 tests failed
  at `MavenArtifactFetcher`. The log shows an HTTP error but not its status code.

The other two are an emulator that refused the APK install (`Failed to install-write all apks`),
which this story does not cover.

## Root cause

- `setup-java` with `cache: gradle` gives every job the same cache key. The first job to finish saves
  the cache, and an existing key is never saved again. Libraries that only other jobs need are
  downloaded on every run, although the log says "Cache hit".
- Robolectric downloads its jars to `~/.m2`, which that cache does not include.

## Requirements

1. A composite action `.github/actions/android-gradle-cache` replaces `cache: gradle` in every Android
   workflow. It caches `~/.gradle/caches/modules-2`, `~/.gradle/wrapper` and `~/.m2/repository/org/robolectric`.
2. Each kind of job has its own scope (`unit`, `lint`, `compile`, `emulator`, `build`), and exactly one
   job saves each scope. Other jobs and workflows only restore.
3. The key changes with the Gradle files and with the Android versions the Robolectric tests use.
4. Caches are saved on `main`. A pull request saves only when it found no cache at all, so that
   dependency PRs do not push the caches of `main` out of the 10 GB limit.
5. The `build` scope, whose jars the nightly CVE scan reads, never starts from a cache made for older
   Gradle files. Otherwise a vulnerable jar would stay in it after the upgrade.
6. CI test and build jobs try Google's mirror of Maven Central first, because GitHub removes caches when
   the repository passes 10 GB. The Google Play release build stays on Maven Central (owner decision,
   2026-12-28) until BITB-493 checks every library against a recorded checksum.
7. No new third-party action.

## Acceptance criteria

- [x] A test fails if a workflow goes back to `cache: gradle`, if a job runs Gradle without the action,
      or if two jobs save the same scope.
- [x] Android CI is green on the PR without any cache (`dd7dfd68`), and on `main` with every scope restored
      (run 52372506617).
- [x] `docs/CONTRIBUTING.md` explains the scopes and what to do when a job is added.
- [x] After merge: a run on `main` saves the scopes (52358812606) and the next one restores them (52372506617).

## Follow-ups

- BITB-493: check every library against a recorded checksum, refreshed automatically, then let releases use
  the mirror.
- BITB-530: the nightly CVE scan can pass without any jars to scan.
- BITB-522: the emulator sometimes hangs while installing the app.
- Watch the cache size after the first dependency update; other caches share the same 10 GB.
