---
id: BITB-514
status: todo
priority: P3
kind: chore
size: S
created: 2026-12-27
prs: [1528]
---

# BITB-514: Report Backend and Web Test Coverage in CI

**Prompted by:** a check of an external (DeepWiki) improvement analysis against the code, 2026-12-27.

## Problem

No workflow reports test coverage, so a module can lose its tests without anyone seeing it.

- `test_update.yml` runs `pytest -v --tb=short` with no `--cov`.
- `frontend/package.json` has a `test:coverage` script (`vitest run --coverage`), but no coverage
  provider (`@vitest/coverage-v8` or `-istanbul`) is in its dependencies, so the script has
  nothing to measure with.

The gap is noted in `docs/TECHNICAL_DEBT.md`, `docs/TASKS.md` and as one line of BITB-011, but no
story covers the backend.

## Acceptance criteria

- [ ] Backend CI reports coverage for `api/` (`pytest-cov`), visible in the job summary
- [ ] `npm run test:coverage` works from a clean `npm ci`, and frontend CI reports it
- [ ] No failing threshold yet: record the measured baselines in this story
- [ ] README roadmap and `docs/TECHNICAL_DEBT.md` "Code Coverage" updated

## Out of scope

A minimum threshold (decide once the baselines are known) and Android or iOS coverage.

## Related

BITB-011 (its "CI enforces 80%+ coverage" line covers the frontend only).
