---
id: BITB-562
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-30
depends_on: []
---

# BITB-562: Every Dependabot Python Bump Fails on the OpenShell Image's Copied Requirements

**Found by:** the backlog routine of 2026-12-30, on PRs #1541 and #1536.

## Problem

`api/tests/test_openshell_image_inputs.py` (BITB-504) requires
`k8s/openshell/image/requirements*.txt` to be byte-identical to `api/requirements*.txt`.
Dependabot (`.github/dependabot.yml`, `pip` in `/api`) edits only the originals, so
`Backend API Tests` fails on its pull requests until somebody copies the file by hand. A
dependency update, security fixes included, cannot merge on its own.

## Acceptance criteria

- [ ] A Dependabot bump of `api/requirements*.txt` can pass `Backend API Tests` without a manual
      edit, and the sandbox image still cannot drift from the repository's requirements.
- [ ] #1541 and #1536 (or their successors) are green.
