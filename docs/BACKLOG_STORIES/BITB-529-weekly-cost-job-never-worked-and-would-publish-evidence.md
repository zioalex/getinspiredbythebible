---
id: BITB-529
status: done
priority: P2
kind: chore
size: S
created: 2026-12-28
prs: [1544]
---

# BITB-529: The Weekly Cost Job Has Never Worked, and Would Publish Its Evidence

## Problem

`Weekly Cost Evidence Collection` (`.github/workflows/cost-evidence-weekly.yml`, BITB-150) has failed
on all 10 scheduled runs since 2026-10-26 (and on its 5 push runs on 2026-10-22). Checked 2026-12-28:

1. **No Azure login.** In the run of 2026-12-28 `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`,
   `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` and `DATABASE_URL` are all empty, so the collector stops
   at "set AZURE_CLIENT_ID, ...". The other Azure workflows use the `ARM_*` secrets. Those belong to
   the deploy account; the collector was designed for a separate read-only one.
2. **It cannot commit its result.** `Commit evidence` pushes to `main`, whose ruleset requires a pull
   request with one approval. Adding the secrets would only move the failure to this step.
3. **It would publish the evidence.** The repository is public. Both the commit and the 30-day
   artifact would expose costs, resource names, alert history and, with `DATABASE_URL`, table and
   index sizes.

## Decision (owner, 2026-12-28): A

- **A (recommended):** remove the schedule, artifact and commit from CI, and run the collector locally
  when needed (`scripts/README_COST_COLLECTION.md`). BITB-150 needs one good collection, not a weekly one.
- **B:** keep it weekly, with the read-only account, and store the evidence privately (for example an
  Azure storage container) instead of in this repository.

Done: the workflow and its five secrets-inventory entries are removed, `cost-evidence/` is gitignored,
and a test fails if a workflow runs the collector with secrets. The collector, its image build check
and the local instructions stay.

## Acceptance criteria

- [x] Owner step: choose A or B
- [x] The scheduled job is removed, or completes a green run
- [x] No cost or database evidence is committed to, or uploaded as an artifact of, this repository
- [x] `scripts/README_COST_COLLECTION.md` and `docs/secrets-inventory.yaml` match the choice
