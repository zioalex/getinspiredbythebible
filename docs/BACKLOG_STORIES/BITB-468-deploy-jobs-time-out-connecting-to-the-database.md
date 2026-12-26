---
id: BITB-468
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-23
prs: [1481]
follow_ups: []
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

## Hypothesis (not confirmed)

The server admits runners only through `AllowAzureServices` (`0.0.0.0`, `deployment/main.tf`). Some
runner egress addresses may not count as Azure services. Other causes (server connection limits,
a brief server-side stall) are not ruled out.

## Ideas

- Log the runner's egress address in the jobs that connect, and compare failing with passing ones.
- If it is the firewall: add a temporary rule for the runner address and remove it with `always()`
  (`db-firewall-cleanup.yml` already sweeps stale client rules).
- Retry the connection a few times. This helps with a stall, not with a blocked address.

## Acceptance Criteria

- [ ] The cause is identified from evidence (runner addresses, server logs)
- [ ] Every deploy job that connects to the database does so reliably, with a test on the workflow
- [ ] Any temporary firewall rule is removed even when the job fails
