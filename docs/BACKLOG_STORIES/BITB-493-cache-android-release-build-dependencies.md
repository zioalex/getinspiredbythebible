---
id: BITB-493
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-26
depends_on: [BITB-492]
---

# BITB-493: Cache What Only the Android Release Build Needs

**Prompted by:** BITB-492 verification.

## Problem

`android-publish.yml` restores the `build` cache scope. On `main`, the `build` job that saves it runs only
`assembleDebug`; `bundleRelease` runs on pull requests and manual runs. Files that only the release build
needs (for example for R8 and release lint) are therefore downloaded on every publish and pull request, and
a rate limit at Maven Central can still fail them. How much is downloaded was not measured.

The CI jobs fill that cache through Google's mirror, and the release build uses only Maven Central (owner
decision, 2026-12-28). Gradle therefore asks Maven Central again about every cached file. In a test project
with 31 files that was 64 requests, against none with a cache filled from Maven Central.

## Decision needed (owner)

Let the release build use the mirror too, or give it a cache of its own, filled from Maven Central.

## Acceptance criteria

- [ ] Owner step: choose one of the two.
- [ ] The amount downloaded by a publish run is measured from its log.
- [ ] If it matters, the `build` job on `main` also builds the release bundle with the throwaway key that
      pull requests use, or resolves the release dependencies in another way.
- [ ] A test fails if the job that saves `build` stops covering the release build.
