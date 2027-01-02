---
id: BITB-577
status: todo
priority: P3
kind: chore
size: XS
created: 2027-01-02
prs: []
depends_on: [BITB-576]
---

# BITB-577: The Deploy Drift Check Stays Green When It Cannot Read Production

## Problem

`scripts/monitor/check_deploy_drift.py` skips a component with a `::warning::` line when `az containerapp show`
fails or returns no image. If that happens for both components, the job is green although nothing was checked,
for example after the app is renamed or the login loses its read access. Nobody sees the warning. The two other
scripts in `prod-deploy-drift.yml` fail when they cannot verify. BITB-576 kept this behaviour on purpose, to
change one thing at a time.

## Acceptance criteria

- [ ] An image that cannot be read fails the check, with a message that says "could not verify", not "drift".
- [ ] One short Azure error does not page: the read is retried before the check fails.
- [ ] Tests cover both cases, and `deployment/README.md` is updated.
