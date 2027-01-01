---
id: BITB-556
status: done
priority: P2
kind: chore
size: XS
created: 2026-12-29
prs: [1566, 1567]
depends_on: [BITB-087]
---

# BITB-556: Move The TestFlight Signing Secrets To A main-only GitHub Environment

## Problem

The four App Store signing secrets are repository secrets, so anyone with write access can read them by dispatching a
workflow from any branch. Recommended owner step of BITB-087.

## Acceptance criteria

- [x] `ios-testflight.yml` runs in the `testflight` environment.
- [x] Owner step: before merging, create the environment `testflight` (deployment branch `main` only, no required
      reviewers) and add `APPSTORE_ISSUER_ID`, `APPSTORE_KEY_ID`, `APPSTORE_KEY_P8` and `APPLE_TEAM_ID` to it.
- [x] Owner step: after merging, dispatch `iOS TestFlight` on `main` with `dry_run` ticked and confirm it passes.
- [x] Owner step: delete the four repository-level secrets, then run the dry run once more.

Confirmed 2026-12-29: the owner created the environment, the dry run passed, the repository secrets were deleted
and a further dry run passed.
