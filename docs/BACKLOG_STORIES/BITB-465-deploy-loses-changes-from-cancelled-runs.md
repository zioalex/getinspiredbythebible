---
id: BITB-465
status: done
priority: P1
kind: chore
size: S
created: 2026-12-23
prs: [1477, 1480]
follow_ups: []
depends_on: []
---

# BITB-465: Deploy Loses Migrations and Builds When Waiting Runs Are Cancelled

## Problem

The deploy workflow compared only `HEAD~1` to decide what changed. Merges that land close together
cancel the waiting runs, so the surviving run never saw their changes. On 2026-12-22 Alembic `r0011`
and `r0012` and the verse-topic seeding were silently skipped while the new backend went live.

## Acceptance Criteria

- [x] Change detection on `main` compares with the last successful deploy; with none, all counts as changed
- [x] `alembic upgrade head` runs on every main deploy, only after the tests passed
- [x] `deploy` cannot start unless the migration job succeeded
- [x] The migration job fails if the database does not end at the head revision
- [x] The seed scripts connect with `sslmode=verify-full` without a `root.crt` file (`scripts/db_url.py`)
- [x] The topic-script startup check passes on the runner, so verse tagging is no longer skipped

## Notes

- Manual runs are not used as a base: they can deploy one component or only plan.
- The first deploy after this change finds no base and rebuilds and reseeds everything.
- Every main deploy now waits for the `production` approval of the migration job, then of `deploy`.
