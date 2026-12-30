---
id: BITB-564
status: todo
priority: P3
kind: chore
size: S
created: 2026-12-30
prs: []
depends_on: [BITB-088]
---

# BITB-564: iOS Uploads From main Fail Once Their Version Is Approved

## Problem

Since BITB-088 every iOS upload (release tag, push to `main`, dispatch) is built with the version in
`.release-please-manifest.json`. App Store Connect closes a version's pre-release train when that version is
approved ("The train version is closed for new build submissions", reported in Apple developer forums; not
checked against an official Apple page). The manifest only changes when a release PR merges, so after a version
is approved every later push-to-`main` upload keeps the same version and is rejected until the next release.
Release gaps have been up to 10 days (v1.63.0 on 2026-12-03, v1.64.0 on 2026-12-13). Release tags are not affected.

The fixed `1.0.0` of earlier uploads had the same problem; BITB-088 did not make it worse.

## Options (owner decision needed)

1. Stop automatic push-to-`main` uploads once the current version is approved; only release tags and manual
   dispatches upload.
2. Give non-tag uploads a version above the approved one (the next patch), so they keep working; they become a
   separate train from the release.
3. Leave it: a failed main upload is expected between releases and tags are the real builds.

## Acceptance criteria

- [ ] The owner picks an option.
- [ ] The chosen behaviour is built, tested and documented in `docs/RELEASE_PROCESS.md` (*iOS publish chain*).
