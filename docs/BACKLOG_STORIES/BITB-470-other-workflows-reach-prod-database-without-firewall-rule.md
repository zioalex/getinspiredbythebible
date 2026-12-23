---
id: BITB-470
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-23
follow_ups: []
depends_on: [BITB-468]
---

# BITB-470: Search Eval and Cost Evidence Reach the Production Database Without a Firewall Rule

## Problem

BITB-468 gave the deploy jobs a temporary firewall rule for runners that `AllowAzureServices` does
not admit. Two other workflows connect to the database from GitHub-hosted runners and have the same
exposure:

- `.github/workflows/search-eval-full.yml`, job `eval-prod`: logs in with the `ARM_*` principal,
  looks up the server FQDN and connects as `search_eval_ro`. It can likely reuse
  `scripts/ci_db_firewall.sh` as it is. Its environment is `search-eval`.
- `.github/workflows/cost-evidence-weekly.yml`: `psql` runs inside a Docker container on the runner
  (`scripts/collect_cost_evidence.py`), using the `DATABASE_URL` secret (optional; presumably the
  production database, the value is not visible from the repo). It uses a different principal
  (`AZURE_*`), and whether that principal may write firewall rules has not been verified. A failed
  SQL step there fails the job after uploading partial evidence.

## Acceptance Criteria

- [ ] Both workflows reach the database from any GitHub runner, or record why not
- [ ] Any temporary rule is removed even when the job fails, with a test on the workflow
- [ ] The `AZURE_*` principal's firewall permission is checked before relying on it
