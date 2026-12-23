---
id: BITB-467
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-23
depends_on: [BITB-466]
---

# BITB-467: Give the OpenShell agent its own account and fork

## Story

As the owner, I want the sandboxed agent to push only to a fork owned by a separate account, so
that containment does not depend on every workflow and branch rule staying correct.

## Acceptance criteria

- [ ] Owner step: a bot account with a fork of this repository and no access to this repository.
- [ ] `k8s/openshell/providers/github.yaml` allows push to the fork only, and the stored token is the bot's.
- [ ] A PR opened from the fork by the agent receives no repository secrets.
- [ ] The owner's personal token is removed from OpenShell and revoked.
