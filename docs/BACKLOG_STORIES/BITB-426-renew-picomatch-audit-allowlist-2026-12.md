---
id: BITB-426
status: in-review
priority: P1
kind: chore
size: XS
created: 2026-12-16
prs: [1435]
follow_ups: []
depends_on: [BITB-339]
---

# BITB-426: `Security & Dependency Check` Red on `main` Again: Renew the picomatch Allowlist Entry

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

**Second failure found in CI (2026-12-16).** A new critical advisory,
[GHSA-p4f5-76q4-ffq7](https://github.com/advisories/GHSA-p4f5-76q4-ffq7) (vite 8.3.0-8.3.6, dev server
remote code execution), appeared the same day. A fixed release exists (8.3.7+), so it is upgraded, not
allowlisted: the lockfile now resolves vite 8.3.8 (transitively via vitest and `@vitejs/plugin-react`;
no `package.json` change; rolldown bumps ride along).

**Fix.** Upgrade vite in the lockfile, and renew the picomatch entry by a bounded 30 days (`reviewBy: 2027-01-15`) and update its
"checked" note. The gate itself is untouched. The existing test in
`frontend/scripts/npm-audit-gate.test.mjs` derives its date from the entry's `reviewBy`, so it
needs no change.

## Acceptance criteria

- [x] Lockfile resolves vite >= 8.3.7; `npm ls vite` shows 8.3.8 only
- [x] `node scripts/npm-audit-gate.mjs` exits 0 in `frontend/`
- [x] `npx vitest run scripts/npm-audit-gate.test.mjs` passes
- [x] Gate code unchanged
- [ ] Owner step: when a patched picomatch is published, bump the lockfile and delete the entry
      (the gate fails again on 2027-01-15 otherwise).
