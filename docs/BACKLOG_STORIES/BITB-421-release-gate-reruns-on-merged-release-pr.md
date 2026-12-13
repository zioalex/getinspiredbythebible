---
id: BITB-421
status: in-review
priority: P2
kind: chore
size: XS
created: 2026-12-13
prs: [1421]
depends_on: [BITB-367, BITB-389]
---

# BITB-421: The Release Gate Must Not Re-Run on an Already Merged Release PR

## Problem

Release PR 1376 (v1.64.0, shipping R1) merged at 17:20:29 on 2026-12-13. Merging added the
`autorelease: tagged` label, which re-triggered `release-gate.yml`; the owner closed milestone R1 about
40 seconds later, so that run picked R2 as "the lowest open milestone" and rewrote the merged PR's
description and preview comment as "Not ready to release: R2 ... 9 of 9 stories are not done".
The release itself was correct; the record on the PR was wrong.

## Acceptance criteria

- [x] The `gate` job does not run when `github.event.pull_request.merged` is true
- [x] `scripts/test_workflow_concurrency.py` pins that condition
