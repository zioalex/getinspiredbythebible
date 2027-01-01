---
id: BITB-566
status: done
priority: P1
kind: chore
size: XS
created: 2026-12-31
prs: [1586]
follow_ups: []
depends_on: []
---

# BITB-566: Two Stale npm Audit Exceptions Would Turn CI Red on 2027-01-05

## Problem

The frontend audit gate (`frontend/scripts/npm-audit-gate.mjs`) fails CI when an allowlist entry is
past its `reviewBy`. The braces entry (GHSA-vfj7-8cjw-p6xm) had `reviewBy: 2027-01-04`, so CI would
have failed from 2027-01-05, and the picomatch entry (GHSA-fc5q-39xc-vjpf) had `2027-01-15`.

## Re-check (2026-12-31)

`npm audit` in `frontend/` reports neither advisory. The lockfile resolves braces 3.0.3 and
picomatch 2.3.2, 4.0.5 and 4.0.7. Why the advisories are no longer reported is not known.

## Fix

- Empty the allowlist. If an advisory returns, the gate fails closed.
- Drop the test that required the picomatch entry; the real allowlist must still parse, and any
  entry in it must be well formed.
- Bump js-yaml 4.3.2 to 4.3.3 and ws 8.23.1 to 8.23.4 in the lockfile (both had high advisories on
  this branch; same hunks as PR #1585).

## Acceptance criteria

- [x] `npm audit` reports neither the braces nor the picomatch advisory
- [x] `frontend/audit-allowlist.json` has no entries
- [x] `node scripts/npm-audit-gate.mjs` exits 0 in `frontend/`
- [x] `npx vitest run`, lint, type check and build pass
- [x] Gate code and `package.json` unchanged
