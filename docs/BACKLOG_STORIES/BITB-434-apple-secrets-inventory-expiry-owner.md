---
id: BITB-434
status: done
priority: P3
kind: chore
size: XS
created: 2026-12-18
prs: [1440]
---

# BITB-434: Record Expiry and Owner of the Apple Secrets in the Secrets Inventory

**Prompted by:** BITB-087 (PR 1439 added four Apple App Store Connect secrets to
`docs/secrets-inventory.yaml` without `expires` and `owner`).

## Problem

`scripts/check_secrets_inventory.py --completeness` expects every inventory entry to state when it
expires and who owns it. The four Apple secrets added for the TestFlight workflow had neither.

## Requirements

- Set `expires: never` (App Store Connect API keys only stop working when revoked) and
  `owner: zioalex` on the four Apple secrets. Data-only, no behaviour change.

## Acceptance criteria

- [x] The four Apple secrets in `docs/secrets-inventory.yaml` carry `expires` and `owner`.
- [x] `check_secrets_inventory.py --completeness` passes.
