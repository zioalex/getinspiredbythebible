---
id: BITB-468
status: in-progress
priority: P2
kind: chore
size: S
created: 2026-12-23
prs: [1481, 1485]
follow_ups: [BITB-470]
depends_on: []
---

# BITB-468: Deploy Jobs Sometimes Time Out Connecting to the Production Database

## Problem

Some GitHub runner jobs cannot open a connection to the production PostgreSQL server and give up
after 60 seconds, while other jobs of the same run connect. Seen on 2026-12-22:

- `run-migrations` in [run 51182163919](https://github.com/zioalex/getinspiredbythebible/actions/runs/51182163919)
  (first attempt); the second attempt connected.
- `seed-database (web)` and `seed-database (schlachter)` in
  [run 51195393026](https://github.com/zioalex/getinspiredbythebible/actions/runs/51195393026).

Since BITB-465, `deploy` needs a successful `run-migrations`, so one timeout blocks the release, and
a run that is not green makes the next one rebuild and reseed again.

## Cause (strong inference, not confirmed by server logs)

The server admits runners only through `AllowAzureServices` (`0.0.0.0`, `deployment/main.tf`).
Each GitHub runner log prints a `Region:` line. Over the last 90 `azure-deploy.yml` runs (60
database job logs read):

- every TCP connect timeout was on a runner with an AWS-style region (`us-east-1`, `us-west-2`;
  3 of 3);
- the 28 successful connections were all on Azure-style regions.

So some runners are not inside Azure and the "Azure services" rule does not admit them. This has
not been confirmed from the server's logs, and server connection limits or a brief stall are not
strictly ruled out.

## Implemented

- `scripts/ci_db_firewall.sh open|close`: when the server is not reachable, adds a temporary
  `gha-<epoch>-<run>-<attempt>-<job>[-<translation>]` rule for the runner's egress address, waits
  until the port opens, and removes the rule in an `if: always()` last step.
- `run-migrations`, `seed-database` and `seed-database-post` in `azure-deploy.yml` use it.
- `db-firewall-cleanup.yml` now runs daily and also deletes `gha-*` rules older than 6 hours.
- Tests: `scripts/test_ci_db_firewall.py`, `api/tests/test_deploy_workflow_db_firewall.py`.
- The other workflows with the same exposure are BITB-470.

## Acceptance Criteria

- [ ] The cause is identified from evidence (runner addresses, server logs)
- [ ] Every deploy job that connects to the database does so reliably, with a test on the workflow
- [ ] Any temporary firewall rule is removed even when the job fails
- [ ] Owner step: after merge, check a deploy log shows "was blocked, reachable after rule" and
      the rule is removed

## Follow-ups

- BITB-470: the search-eval and cost-evidence workflows connect to production the same way.
