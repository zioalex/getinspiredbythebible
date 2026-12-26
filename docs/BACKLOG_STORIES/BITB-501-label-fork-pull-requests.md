---
id: BITB-501
status: todo
priority: P3
kind: chore
size: S
created: 2026-12-26
prs: []
depends_on: [BITB-500]
---

# BITB-501: Label fork pull requests with their kind

## Problem

`.github/workflows/pr-kind.yml` classifies every pull request but applies the `kind/<kind>` label,
the milestone and the WIP-limit warning only when `head.repo.full_name == github.repository`. A
`pull_request` run from a fork gets a read-only token, so it cannot label. Pull requests from the
OpenShell bot's fork (`vq-devbot0`, BITB-467) therefore have no kind label, no milestone, and do
not count toward the WIP limit.

## Acceptance criteria

- [ ] A fork pull request gets its `kind/<kind>` label and milestone, from a job that never
      checks out or runs the pull request's code with a write token (for example `workflow_run`
      on the PR Kind result, reading only its output).
- [ ] Fork product pull requests count toward the WIP limit.
- [ ] Tests for the new path.
