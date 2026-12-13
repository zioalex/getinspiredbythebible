---
id: BITB-400
status: todo
priority: P3
kind: chore
size: XS
created: 2026-12-10
depends_on: []
---

# BITB-400: Mark Test Feedback Submissions So They Don't Skew Triage

**Prompted by:** the 2026-12-09 triage. A real feature request (audio speed, BITB-407) arrived from
`test@example.com`, and nothing distinguishes test entries from real ones.

## Current state

`ContactSubmission` statuses are only `new`, `read`, `replied`, `resolved`
(`api/feedback/models.py`); nothing marks or filters reserved test domains (`example.com`,
`example.org`, `.test`, `.invalid`).

## Approach

Add an `is_test` flag (set automatically for reserved test domains, settable in admin), exclude
flagged rows from the weekly report, and keep them visible in admin under a filter. Tests for the
domain rule and the report exclusion.

## Acceptance criteria

- [ ] Reserved test domains are flagged on submit (pytest)
- [ ] Weekly report excludes flagged rows; admin can filter and re-flag
