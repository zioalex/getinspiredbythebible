---
id: BITB-423
status: todo
priority: P2
kind: chore
size: XS
created: 2026-12-16
depends_on: [BITB-399]
---

# BITB-423: Test the Feedback-to-Blocked-Sample Join Against a Real Database

**Prompted by:** BITB-399 verification (finding 5).

## Problem

BITB-399 stores `message_id` on `blocked_message_samples` so a feedback row with
`model_used = 'content_safety'` can be joined to its sample. Unit tests prove the same id reaches
the sample and the reply, and the column types match, but no test runs the join on a real
PostgreSQL. The migration round-trip and drift tests also only run where pgvector exists (CI).

## Requirements

1. A DB-backed test (same fixture as `test_alembic_migrations.py`) that inserts a blocked sample and a
   feedback row sharing a `message_id` and asserts the join returns `decided_by`, `reason` and
   `violated_categories`.
2. Document the dedup caveat: a repeated text keeps only the latest turn's `message_id`, and an
   input-filter repeat sets it to NULL.

## Acceptance criteria

- [ ] Join test passes in CI against PostgreSQL 16 + pgvector
- [ ] Dedup caveat noted in `docs/HOW-TO-EXPORT-BLOCKED-SAMPLES.md`
