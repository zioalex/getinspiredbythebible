---
id: BITB-481
status: todo
priority: P1
kind: nfr
milestone: R3
size: M
created: 2026-12-25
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

- [ ] List every table the app reads and writes at runtime, from the code.
- [ ] Terraform and a migration create the login and its grants.
- [ ] An integration test runs the app's flows as that login, and shows that changing scripture text
      or the schema is refused.
- [ ] `docs/SECURITY.md` and `deployment/README.md` describe the two logins.
- [ ] Owner step: apply Terraform, switch the app's connection string, confirm chat, search and
      feedback work in production.

## Related

BITB-005, BITB-112, BITB-470 (filed in PR 1485)
