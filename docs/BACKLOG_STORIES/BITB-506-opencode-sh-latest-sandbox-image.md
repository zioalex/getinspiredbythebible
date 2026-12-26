---
id: BITB-506
status: in-review
priority: P2
kind: chore
size: S
created: 2026-12-26
prs: [1519]
depends_on: [BITB-504]
---

# BITB-506: Make opencode.sh use the latest sandbox image, or the one given on the command line

## Problem

`k8s/openshell/opencode.sh` pins one image tag. `openshell-image.yml` publishes a new tag
(`<OpenCode version>-<commit sha>`) on every push to `main` that changes the image, so each
image change (BITB-504 is the first that matters to agents) needs a hand edit of the pin, or
`OPENSHELL_IMAGE` set by hand, before a new sandbox gets it.

## Requirements

- `--image <ref>` (or `--image=<ref>`), placed before the command, selects the image for a new
  sandbox. `OPENSHELL_IMAGE` still works; the flag wins.
- Without either, a new sandbox uses the tag of the newest image published from `main`, found
  without a token: the newest commit on `main` that touched `k8s/openshell/image`, the OpenCode
  version in the Dockerfile at that commit, and a check that the tag exists in GHCR.
- If that cannot be resolved (offline, rate limit, tag not published yet) the script says why and
  falls back to the pinned tag, which stays in the script as the last known image.
- The chosen image is printed. An image given for a sandbox that already exists is reported as
  ignored (the image only applies when the sandbox is created: `opencode.sh rm` first).

## Acceptance criteria

- [x] Tests cover the flag, both forms, the environment variable, the precedence, auto-detection
      (including the tag it builds), each fallback, and the existing-sandbox notice.
- [x] `k8s/openshell/README.md` documents the three ways to choose an image.
- [ ] Owner step: after BITB-504 merges and its image is published, run `opencode.sh rm` and
      `opencode.sh`, and confirm that the printed image is the new tag.

## Out of scope

- A moving tag such as `main` in the workflow (needs the `workflow` scope; an owner change).
- Detecting which image an existing sandbox runs.

## Notes

- Assumes the publish job's tag is always `<version>-<sha of a main commit that touched
  k8s/openshell/image>`, which is how `openshell-image.yml` builds it. A change to only the
  workflow publishes a tag for its own commit; the newest image-directory commit still has a
  valid, equivalent image.
- Up to two unauthenticated GitHub API calls per new sandbox (the limit is 60 per hour per
  address); a failure falls back to the pinned tag instead of stopping.
