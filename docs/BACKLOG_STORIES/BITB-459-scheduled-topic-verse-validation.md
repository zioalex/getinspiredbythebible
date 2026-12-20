---
id: BITB-459
status: todo
priority: P2
kind: chore
size: S
created: 2026-12-20
depends_on: [BITB-301]
---

# BITB-459: Scheduled CI Check That Every Topic Verse Still Resolves in Every Translation

**Prompted by:** BITB-301 added `frontend/scripts/validate-topics.mjs`, which can only run by hand.

## Problem

The topic pages render 12 curated verse lists in 11 translations and throw when any verse is missing
(so ISR keeps serving the last good page). A translation reload, a re-numbered Psalm or a changed
book-name alias could make a page start failing at its next revalidation, and nobody would know until a
visitor hit it. `validate-topics.mjs` already checks every reference against every translation of a running
API and exits 1 on a miss, but nothing runs it: the pull-request pipeline has no live scripture database
(`integration-tests` uses a local stack without the full translation set), so it is not part of CI.

## Requirements

1. A scheduled (weekly) and `workflow_dispatch` GitHub Actions workflow that runs
   `node frontend/scripts/validate-topics.mjs --api "$API_BASE_URL" --out review.md` against production.
   The API base address comes from a repository variable or secret, never a literal in the workflow.
2. Upload `review.md` as an artifact (14-day retention) and write the failure list to the job summary.
3. Distinguish a network error (exit non-zero with a clear message, like `model-existence-probe.yml`'s
   exit 2) from a real missing verse (exit 1).
4. Document the workflow in `docs/CONTRIBUTING.md` -> *Scheduled workflows*.

## Acceptance criteria

- [ ] Workflow runs on schedule and by hand; failing verse lists appear in the job summary
- [ ] No host address literal in the workflow
- [ ] **Owner step:** add the repository variable holding the production API base address
