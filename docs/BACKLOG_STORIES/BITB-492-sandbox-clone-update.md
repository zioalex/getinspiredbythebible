---
id: BITB-492
status: done
priority: P3
kind: chore
size: XS
created: 2026-12-26
prs: [1508]
---

# BITB-492: Update the sandbox clone when the start script runs

## Problem

`k8s/openshell/opencode.sh` cloned the repository once and never updated it, so a sandbox kept
running old plugins and scripts.

## Acceptance criteria

- [x] A later start fast-forwards a clone that is on `main` without local edits.
- [x] Another branch, local edits or local commits leave the clone as it was, and the start goes on.
