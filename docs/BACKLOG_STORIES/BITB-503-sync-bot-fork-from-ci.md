---
id: BITB-503
status: done
priority: P2
kind: chore
size: S
created: 2026-12-26
prs: [1515, 1517, 1544]
depends_on: [BITB-500]
---

# BITB-503: Sync the bot fork from CI after every merge to main

## Problem

The OpenShell bot's token (`vq-devbot0`, `public_repo` only) cannot bring a change under
`.github/workflows/` into its fork: GitHub refuses both `git push` and `merge-upstream` with HTTP 422
(tested 2026-12-26, BITB-500). The fork's `main` then stops at the first merged workflow change.

## Decision (owner, 2026-12-26)

Keep the sandbox token without the `workflow` scope, so the agent still cannot change workflows.
Sync the fork from this repository's CI after every merge, with a separate fine-grained token of
`vq-devbot0` limited to the fork (Contents and Workflows read and write), stored as the repository
secret `BOT_FORK_SYNC_TOKEN`. A schedule was rejected: runs every 5 minutes at best, often late,
and a fork's schedules stop after 60 days without activity.

## Changes

- `.github/workflows/sync-bot-fork.yml`: on push to `main` and by hand; this repository only; no
  `GITHUB_TOKEN` permissions; no checkout; one secret; one call,
  `merge-upstream` on the fork's `main`.
- `scripts/test_sync_bot_fork_workflow.py` keeps it that narrow.
- `docs/secrets-inventory.yaml` and `secrets-expiry-check.yml`: the new token is listed and its
  expiry checked weekly.
- `k8s/openshell/README.md` → *Fork sync and CI on the bot's pull requests*.

## Acceptance criteria

- [x] Owner step: `BOT_FORK_SYNC_TOKEN` created (fork only, Contents and Workflows read and write)
      and saved as a repository secret.
- [x] The workflow's triggers, permissions, secret and API call are pinned by tests.
- [x] After this PR merges (it adds a workflow file), the push run brings it into the fork's `main`:
      `vq-devbot0/getinspiredbythebible` `main` equals this repository's `main`. Checked 2026-12-26:
      the push run for merge commit `ae593a0` logged "merge_type: fast-forward - Successfully
      fetched and fast-forwarded from upstream zioalex:main", and both `main` branches point at it.
- [x] Owner step: record the token's expiry date in `docs/secrets-inventory.yaml` (2027-12-25, the date GitHub reports).
