---
id: BITB-389
status: in-review
priority: P2
kind: chore
size: S
created: 2026-12-07
prs: [1390]
depends_on: [BITB-367]
---

# BITB-389: The Release PR Description Must Say What Is Still Required to Ship

## User story

As the **owner**, when I open the Release PR I want its description to tell me, in plain words, what is
still required before it can ship and who has to do it, so I do not have to read a flat list and work
out which stories have not even started.

## Problem

Observed 2026-12-07 on Release PR #1376 (v1.63.1, held for R1). The description is release-please's
changelog only. What is missing for the release lives in a separate bot comment, which is a flat list:
`BITB-288 blocked`, `BITB-322 in-review`, `BITB-359 todo`, nine lines with no sign of which stories have
not started, which wait for the owner, and which only need a status change. The owner took a while to
read that five of the nine had not been started at all.

## Requirements

1. `release_notes.py status --milestone R1 [--title] [--version] [--open-prs FILE] [--hotfix]` prints a
   markdown block: a headline (held, complete or hotfix), the count of stories not done, and one table
   per state (blocked, in progress, in review, not started) with the first unticked acceptance
   criterion (+N more), the priority and who acts (owner, build session, both, or bookkeeping only).
   It also states whether `release-notes/<version>/` exists.
2. `release_notes.py splice-status BLOCK < body` puts the block at the top of a PR body and replaces an
   earlier copy, so it is idempotent.
3. `release-gate.yml` applies it to the Release PR description on every run. release-please rewrites
   the body when it updates the PR, and the gate runs again on that edit.
4. The block never contains a `---` line and sits above release-please's header. release-please reads
   only what is between the first and the last `---` line, so the tag and the GitHub Release body stay
   identical (verified against its `splitBody`, ported into the tests).

## Acceptance criteria

- [x] Unit tests: states and order, counts, done and other-milestone stories hidden, complete and
      hotfix headlines, open PRs, user-notes line, owner steps and multi-line criteria, pipe escaping,
      idempotent splice, replacement of an old block, and the release-please body parsing the same
      before and after the splice.
- [x] `docs/RELEASE_PROCESS.md` ("Product releases") describes the block.
- [ ] Owner step: after merge, open the Release PR (#1376) and check the top of its description shows
      the block. Then push any commit to `main` (or wait for the next one): release-please rewrites
      the description and the block must come back within a minute.
- [ ] Owner step: merge the next Release PR and confirm the GitHub Release body and the tag are as
      before (no block in the release notes).

## Out of scope

- The bot comment stays as it is (it still carries the draft product notes).
- Moving stories between milestones (BITB-380 / #1389).
