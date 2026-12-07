---
id: BITB-381
status: todo
priority: P2
kind: chore
size: XS
created: 2026-12-02
depends_on: [BITB-325]
---

# BITB-381: Run `make test-makefile` in CI So the Makefile Audit Cannot Go Stale on `main`

## Problem

`make test-makefile` (BITB-220) checks that `docs/MAKE_TARGET_AUDIT.md` matches the Makefile
and that docs reference only real targets. No workflow in `.github/workflows/` runs it, and
`make test` does not depend on it. A PR can therefore add a Make target, with its
`scripts/make_target_audit.json` entry and tests, while every check stays green, and leave the
committed report stale on `main`.

This happened twice while BITB-325 (#1302) was open:

- BITB-363 (#1343) added `verify-llama-egress`.
- BITB-377 (#1356) added `clean-worktrees`.

Each time, `test_report_is_current` failed on the next merge from `main`, and #1302 had to
regenerate the report by hand.

## Proposal

Add a CI job, path-filtered to `Makefile`, `scripts/audit_make_targets.py`,
`scripts/make_target_audit.json`, `scripts/test_make_targets.py`, `docs/**` and `scripts/**`,
that runs `make test-makefile`. Alternatively, add `test-makefile` as a prerequisite of
`make test`. The tests need no Docker, cloud or network access.

## Acceptance criteria

- [ ] A PR that adds a Make target without regenerating `docs/MAKE_TARGET_AUDIT.md` fails CI
      with the `--write` hint
- [ ] A PR that adds a doc reference to a missing `make <target>` fails CI
- [ ] `docs/CONTRIBUTING.md` (or the workflow table in `AGENTS.md`) names the new job

## Depends on

BITB-325 (#1302), which makes `make test-makefile` green on `main` in the first place.
