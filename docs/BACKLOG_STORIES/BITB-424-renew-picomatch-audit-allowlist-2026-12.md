---
id: BITB-424
status: done
priority: P1
kind: chore
size: XS
created: 2026-12-16
prs: [1435]
follow_ups: []
depends_on: [BITB-339]
---

# BITB-424: `Security & Dependency Check` Red on `main` Again: Renew the picomatch Allowlist Entry

**Bug.** On 2026-12-16 the frontend audit gate fails on `main` and every PR: the picomatch
allowlist entry (GHSA-fc5q-39xc-vjpf, added by BITB-339) passed its `reviewBy` of 2026-12-15, so
the gate reports it as expired. The gate worked as designed; the entry needed its review.

**Re-check (2026-12-16).**

- `npm view picomatch`: `latest` is still 4.0.7, last published 2026-08-24. The advisory affects
  `<=4.0.7`, so no patched release exists in any line (2.x, 3.x, 4.x); the lockfile cannot resolve
  to a fix. Nothing to upgrade.
- Reason still holds: picomatch is reached only through dev/build tooling (vite, vitest,
  tinyglobby, micromatch) and `@parcel/watcher` (next-intl's dev/build file watcher), all on
  repo-controlled patterns. `npm audit --omit=dev` reports a single moderate finding (nested
  `semver` under `sharp`, below the gate's threshold) and nothing high or critical.
- The other entry, braces (GHSA-vfj7-8cjw-p6xm, `reviewBy: 2027-01-04`), is still accurate:
  3.0.3 is still the newest braces, reached via micromatch from fast-glob@3.3.1
  (`eslint-config-next`) and tailwindcss. Left unchanged.

**Fix.** Renew the picomatch entry by a bounded 30 days (`reviewBy: 2027-01-15`) and update its
"checked" note. The gate itself is untouched. The existing test in
`frontend/scripts/npm-audit-gate.test.mjs` derives its date from the entry's `reviewBy`, so it
needs no change.

## Acceptance criteria

- [x] `node scripts/npm-audit-gate.mjs` exits 0 in `frontend/`
- [x] `npx vitest run scripts/npm-audit-gate.test.mjs` passes
- [x] Gate code unchanged
- [ ] Owner step: when a patched picomatch is published, bump the lockfile and delete the entry
      (the gate fails again on 2027-01-15 otherwise).
