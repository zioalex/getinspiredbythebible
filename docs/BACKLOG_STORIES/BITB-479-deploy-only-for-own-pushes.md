---
id: BITB-479
status: done
priority: P0
kind: chore
size: XS
created: 2026-12-25
prs: [1499]
---

# BITB-479: Deploy only after pushes to this repository's main

## Problem

`azure-deploy.yml` follows the test workflow with `workflow_run` and `branches: [main]`. That
filter compares the branch name only, and nothing else checked where the triggering run came from.

## Acceptance criteria

- [x] After a test run, deploy jobs run only if that run was a push to this repository.
- [x] A test fails if the guard is removed or another workflow adds a `workflow_run` trigger.
