---
id: BITB-500
status: done
priority: P2
kind: chore
size: S
created: 2026-12-26
prs: [1513, 1515, 1517]
follow_ups: [BITB-501, BITB-503]
depends_on: [BITB-467]
---

# BITB-500: Let the bot sync its fork, and run CI on its pull requests without approval

## Problem

Two gaps left after BITB-467 before the OpenShell agent can work on its own:

1. **Fork sync.** The bot's token has `public_repo` only (no `workflow`), so GitHub refuses a
   `git push` that brings changes to `.github/workflows/` into the fork. The fork's `main` falls
   behind, and the agent cannot bring it up to date itself.
2. **CI approval.** Every workflow on a pull request from `vq-devbot0` stops at **Approve and
   run** (16 runs held on pull requests 1511 and 1512, 2026-12-26), because the bot is a
   first-time contributor.

## Decisions (owner, 2026-12-26)

- Sync with GitHub's `merge-upstream` API; the token keeps `public_repo` only. If GitHub refuses
  it for workflow-file changes, adding the `workflow` scope is the fallback (a new decision).
- CI: set the fork approval policy to *first-time contributors* and merge one bot pull request.
  No GitHub setting removes the approval for a first-time contributor, and the bot is not added
  as a collaborator (BITB-467).

## Changes

- `k8s/openshell/providers/github.yaml`: allow `POST /repos/vq-devbot0/getinspiredbythebible/merge-upstream`
  and nothing else new.
- `k8s/openshell/opencode.sh`: sync the fork's `main` after the token is attached; a failure is
  reported and the start goes on. The profile fingerprint is updated.
- `k8s/openshell/README.md` → *Fork sync and CI on the bot's pull requests*.

## Acceptance criteria

- [x] The profile's only new write is the bot fork's `merge-upstream`
      (`scripts/test_openshell_github_provider.py`).
- [x] `opencode.sh` syncs the fork only with a provider whose profile matches the committed one,
      after attaching it, and a failed sync does not stop the start (`scripts/test_openshell_opencode.py`).
- [x] Owner step: delete and re-import the `github` profile
      (`openshell provider delete github`, `openshell provider profile delete github --global`,
      import `providers/github.yaml`, create the provider again from the bot's token).
- [x] Owner step: in a sandbox, `merge-upstream` brings a change to `.github/workflows/` into the
      fork. If GitHub refuses it without the `workflow` scope, record the error here and decide.
      **Refused, 2026-12-26** (throwaway branch `claude/test-fork-sync`, one comment line in
      `commitlint.yml`): HTTP 422, "refusing to allow a Personal Access Token to create or update
      workflow `.github/workflows/commitlint.yml` without `workflow` scope". Decided (owner): keep
      the sandbox token without that scope and sync after every merge from CI with a separate
      fork-only token (BITB-503).
- [x] Owner step: Settings → Actions → General → fork pull request approval set to
      *Require approval for first-time contributors*.
- [x] Owner step: one bot pull request approved and merged (done: 1511, 1512); the next one runs
      its workflows without approval. Checked 2026-12-26: PR 1516 from `vq-devbot0` ran 15
      workflows with no run held at **Approve and run**.

## Follow-ups

- BITB-501: label fork pull requests with their kind.
- BITB-503: sync the bot fork from CI after every merge to `main`.
