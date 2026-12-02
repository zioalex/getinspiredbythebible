---
id: BITB-379
status: done
priority: P1
kind: chore
size: XS
created: 2026-12-02
prs: [1366]
---

# BITB-379: npm Audit Gate Red on Every PR (cross-spawn critical, ws high)

## Problem

On 2026-12-01 two new advisories hit the frontend lockfile, and the `Security & Dependency Check`
job (`frontend/scripts/npm-audit-gate.mjs`, fails on high/critical) went red on every PR cut from
`main`:

- **critical** `cross-spawn` 7.0.0-7.0.6: command injection on Windows when spawning batch files
  ([GHSA-ghv9-86vm-4v8m](https://github.com/advisories/GHSA-ghv9-86vm-4v8m)). The lockfile pinned
  7.0.6.
- **high** `ws`: memory exhaustion via unbounded automatic pong responses
  ([GHSA-37g9-w4hg-h9qr](https://github.com/advisories/GHSA-37g9-w4hg-h9qr)).

Both are transitive dev/tooling dependencies (lint, test, build). `npm audit --omit=dev` was already
clean, so production users were never exposed. First seen on Dependabot PR #1365.

## Fix

`npm audit fix --package-lock-only` in `frontend/`: lockfile-only, no `package.json` range
changes. It moves `cross-spawn` to 7.0.17, patches `ws`, and pulls the `typescript-eslint` packages
from 8.65.0 to 8.74.0 within their existing ranges.

## Acceptance criteria

- [x] `node scripts/npm-audit-gate.mjs` passes: "no blocking high/critical advisories"
- [x] `npx tsc --noEmit`, `npm run lint` (0 errors) and `npx vitest run` (1860 tests) are green
  with the new lockfile
- [ ] `Security & Dependency Check` is green on this PR
