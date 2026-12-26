---
id: BITB-510
status: in-review
priority: P2
kind: chore
size: XS
created: 2026-12-26
prs: []
follow_ups: []
depends_on: [BITB-465]
---

# BITB-510: Run the migration job only when a migration is due

## Problem

BITB-465 made `run-migrations` run on every main deploy, so a deploy with nothing to migrate still
waits for the `production` approval and spends the install/login steps. The reason was real: change
detection used `HEAD~1`, so cancelled runs lost their migrations. Since BITB-465 the diff base is the
last successful deploy, which makes the filter safe to use again.

## Acceptance Criteria

- [x] `run-migrations` runs on a main deploy only when `migration_scripts` changed since the last successful deploy
- [x] The filter covers `scripts/migrations/**`, `api/alembic/**`, `api/alembic.ini`, `scripts/alembic_preflight.py`
- [x] With no usable base the filter reports "changed", so the job runs
- [x] Manual `deploy` runs always run it
- [x] `deploy` accepts a skipped migration job only when no migration was due; failed or cancelled still blocks
- [x] Tests in `api/tests/test_deploy_workflow_migrations.py` cover the above
