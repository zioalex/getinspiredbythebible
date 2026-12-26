---
id: BITB-487
status: todo
priority: P3
kind: chore
size: S
created: 2026-12-25
depends_on: [BITB-480]
---

# BITB-487: Take the Request ID Out of SQL Text, and Lint Hand-Written SQL

**Source:** security review of 2026-12-25 (BITB-480).

## Problem

- `api/scripture/database.py` puts the (now allowlisted, BITB-480) request ID in a comment on every
  statement. SQL text is safest with no request data in it at all. The comment also makes every
  statement unique, so prepared statements are never reused.
- `api/scripture/repository.py` builds its search queries with f-strings. The parameters are bound, but
  the review did not trace every inserted fragment, and Bandit's check for this (B608) is switched off.

## Requirements

1. Measure search latency, query plans and recall with and without the comment. Reused statements can
   get a generic plan, which may hurt the vector searches.
2. If the numbers hold, remove the comment and give another way to match a slow query to a request.
   Otherwise record why it stays.
3. Trace every fragment inserted into the search SQL to a constant or a bound parameter.
4. Switch B608 on, with a reasoned exception on each accepted line.

## Acceptance criteria

- [ ] Measurements are recorded in this story.
- [ ] The comment is removed, or the decision to keep it is written here.
- [ ] The fragment review is recorded, and B608 runs in CI.
- [ ] `docs/TROUBLESHOOTING.md` describes how to trace a slow query.
