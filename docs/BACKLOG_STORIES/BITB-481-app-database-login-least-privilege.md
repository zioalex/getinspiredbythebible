---
id: BITB-481
status: in-progress
priority: P1
kind: nfr
milestone: R3
size: M
created: 2026-12-25
prs: [1526]
---

# BITB-481: The App Uses a Database Login That Can Only Do What the App Needs

**Source:** security review of 2026-12-25 (BITB-480).

## Problem

`deployment/main.tf` builds the app's `DATABASE_URL` from the Postgres administrator login. Any
mistake in the app's data access therefore has administrator reach. BITB-005 makes the database
private; this story limits what a connection can do once it is open.

## Requirements

1. A separate login for the running app: read-only on scripture tables; insert, update and delete
   only on the tables the app writes (feedback, sessions, rate limits, telemetry). No schema changes.
2. Migrations, seeding and backups keep their own privileged login.
3. New tables get their grants in the migration that creates them.
4. The switch has a documented rollback.

## Acceptance criteria

- [x] List every table the app reads and writes at runtime, from the code.
- [x] Terraform and a migration create the login and its grants.
- [x] An integration test runs the app's flows as that login, and shows that changing scripture text
      or the schema is refused.
- [x] `docs/SECURITY.md` and `deployment/README.md` describe the two logins.
- [ ] Owner step: apply Terraform, switch the app's connection string, confirm chat, search and
      feedback work in production.

## Implementation

- Migration `api/alembic/versions/r0014_add_app_login.py` creates `voxquieta_app` without a
  password. `r0013` is claimed by open PR #1522: whichever merges second re-points its
  `down_revision`, and its `loose_quote_mismatch_daily` table needs `SELECT, INSERT, UPDATE` for
  `voxquieta_app`, an `EXPECTED` entry in the test and a row in `docs/SECURITY.md`.
- Terraform uses the app login only when `db_app_password` is set
  (`TF_VAR_DB_APP_PASSWORD`); until then nothing changes.
- The runtime table and privilege list is in `docs/SECURITY.md` ("Database logins");
  `api/tests/test_app_db_login.py` checks it and runs the app's flows as that login.
- Switch-on, rotation and rollback: `deployment/README.md`.

## Related

BITB-005, BITB-112, BITB-470 (filed in PR 1485)
