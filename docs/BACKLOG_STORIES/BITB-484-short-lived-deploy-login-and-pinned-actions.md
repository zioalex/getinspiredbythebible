---
id: BITB-484
status: todo
priority: P1
kind: chore
size: L
created: 2026-12-25
---

# BITB-484: Deploys Use Short-Lived Logins, Narrow Rights and Pinned Actions

**Source:** security review of 2026-12-25 (BITB-480).

## Problem

- The deploy workflow signs in to Azure with a long-lived client secret, exposed to every job of
  a non-PR run through the workflow-level `env`. The login has Contributor on the whole subscription (`deployment/README.md`).
- Third-party GitHub Actions are referenced by tags, which their owners can move.
- The container registry's admin user is on (`deployment/main.tf`).

## Requirements

1. Azure sign-in through OIDC federated credentials, limited to the `production` environment for
   anything that writes. PR plans get a read-only login.
2. The deploy login covers the app's resource groups, not the subscription.
3. Third-party actions are pinned to full commit SHAs, and Dependabot keeps them current.
4. Images are pulled with a managed identity, and the registry admin user is off.

## Acceptance criteria

- [ ] No workflow uses `ARM_CLIENT_SECRET`, and a test fails if it comes back.
- [ ] A test fails on a third-party action that is not pinned to a SHA.
- [ ] PR plan, deploy, migration, seed and destroy jobs still work.
- [ ] Every new `az` command passes `make az-lint`.
- [ ] Owner step: create the federated credentials and role assignments, then delete the old secret.
- [ ] Owner step: require a reviewer on the `production` environment.

## Related

BITB-470 (filed in PR 1485), BITB-479
