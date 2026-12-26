---
id: BITB-467
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-23
prs: [1498, 1502, 1504]
depends_on: [BITB-466]
---

# BITB-467: Give the OpenShell agent its own account and fork

## Story

As the owner, I want the sandboxed agent to push only to a fork owned by a separate account, so
that containment does not depend on every workflow and branch rule staying correct.

## Steps

Click-by-click instructions: `k8s/openshell/README.md` → *Bot account and fork*.

1. Create a second GitHub account and fork this repository with it.
2. On that account, create a classic token with only the `public_repo` scope (a fine-grained token
   cannot open a pull request on a repository it does not belong to).
3. Change the push and pull-request rules in `providers/github.yaml` to match: push to the fork,
   open pull requests on this repository.
4. Store the bot's token as the `github` provider and attach it to a test sandbox.

## Acceptance criteria

- [x] Owner step: a bot account (`vq-devbot0`) with a fork of this repository and no write access
      to this repository.
- [x] `k8s/openshell/providers/github.yaml` allows push to the fork only, and the stored token is the bot's.
      Checked in a sandbox: push to the fork works, push here is refused, and an API write outside
      the rules is denied by policy.
- [x] A PR opened from the fork by the agent receives no repository secrets.
      Checked with draft PR 1503 (closed, not merged): the Azure credentials were empty even in the
      approved `pr-secrets` job, and `OPENROUTER_API_KEY` was empty in the integration tests.
- [ ] The owner's personal token is removed from OpenShell and revoked.
