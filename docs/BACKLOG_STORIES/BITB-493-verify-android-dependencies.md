---
id: BITB-493
status: in-progress
priority: P2
kind: chore
size: M
created: 2026-12-26
prs: [1547]
depends_on: [BITB-492]
---

# BITB-493: Check Every Android Library Against a Recorded Checksum, Then Let Releases Use the Mirror

**Prompted by:** BITB-492 verification, and the owner's question of 2026-12-28: how do we know that the files
on Google's mirror are genuine?

## Problem

- Nothing compares a downloaded Android library with a value we control. Gradle only compares it with the
  checksum published by the same server.
- Release builds use only Maven Central. The cache they restore was filled through the mirror, so Gradle asks
  Maven Central again about every file (64 requests for 31 files in a test project), and a rate limit can
  fail a release.

## Owner decisions (2026-12-28)

- Record the checksums in the repository and check every download against them.
- After that, the release build may use the mirror too.
- When a library changes, the list is refreshed automatically, with as little manual work as possible.

## Plan

1. **Checksum list.** Commit `android/gradle/verification-metadata.xml` (Gradle dependency verification,
   SHA-256). Gradle then stops any build, on CI or a laptop, on a mismatch. The descriptor files (POM and
   `.module`) are checked too: a changed POM could otherwise add an attacker's library, which the refresh
   would then list (reproduced during verification).
2. **Automatic refresh.** A workflow runs on a pull request from this repository that changes the Gradle files
   or `libs.versions.toml`:
   - **Generate** (no secrets, read-only token): Gradle resolves what the test, lint, debug and release builds
     need and writes the list.
   - **Check** (clean runners, no Gradle, no secrets): a script compares the old and the new list. For each new
     file it asks the original repository (Maven Central, Google, the Gradle plugin portal or JitPack), not the
     mirror. The files are split over several runners, because Maven Central limits requests per address, and
     only a part that failed has to run again.
   - **Commit** (the only job with the existing `AUTO_UPDATE_PR_TOKEN`, runs no code from the pull request):
     it commits only that one file to the branch and comments which libraries were added. Old entries stay.
3. **What is never automatic.** If the checksum of an already recorded version changes, or the mirror and the
   original differ, the workflow commits nothing and fails, naming the file. That is the attack this is for.
   Gradle's own update command does not stop here: it silently adds the new checksum as `also-trust` (tested
   with Gradle 9.1.0).
4. **Release build.** All Android jobs, `android-publish.yml` included, use the mirror, because the list is
   enforced. A test fails if the list is missing or verification is switched off.

Details to settle while building: the `aapt2` files for Linux, macOS and Windows must all be listed, or
laptops fail; source and javadoc jars that Android Studio downloads are trusted by name. JitPack builds on
demand, so its files may change without an attack.

**Not covered:** the Robolectric Android jars, which are downloaded outside Gradle and used only in tests; and
whether a library was safe when it was first recorded.

## Acceptance criteria

- [ ] A build fails when a library differs from the list, also when its published checksum matches.
- [ ] A pull request that changes a library version gets the refreshed list without manual work, and CI runs
      on that commit.
- [ ] A changed checksum for a recorded version, or a difference between mirror and original, is never
      committed automatically. Tests cover both.
- [ ] The job that holds the token runs no code from the pull request and can change only the list. A test
      covers this. Pull requests from forks get no token.
- [ ] The release build uses the mirror and is verified against the list.
- [ ] `docs/CONTRIBUTING.md` explains what happens on a library change and what to do when the check fails.
