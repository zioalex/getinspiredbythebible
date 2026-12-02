---
id: BITB-378
status: in-review
priority: P2
kind: chore
size: S
created: 2026-11-29
prs: [1358]
depends_on: [BITB-175]
---

# BITB-378: Open the User What's New PR Automatically, for the Owner to Review

## User story

As the **owner**, when a release's milestone is done I want a PR with the plain-language What's New
in all 11 languages waiting for my review, instead of writing and translating it myself.

## Problem

BITB-175 made users see `release-notes/<version>/<locale>.md`, but writing it stayed manual:
`release_notes.py user` only prints the story titles, and someone had to rewrite them for users,
translate them into ten languages and open the PR before the Release PR could ship.

## Requirements

1. `.github/workflows/user-release-notes.yml` runs on the release-please Release PR and by hand
   (`workflow_dispatch`, optional version and milestone).
2. It drafts only when the milestone gate passes (manual runs skip that), the folder is not on `main`,
   no PR from `release-notes--v<version>` is open, and the milestone has done feature/fix stories.
3. Claude (`anthropics/claude-code-action`, `CLAUDE_CODE_OAUTH_TOKEN`) may only read the repo, write
   under `release-notes/`, and run `release_notes.py check`; the workflow commits only that folder.
4. The PR is opened with `RELEASE_PLEASE_TOKEN` (so CI runs on it), assigned to the owner, labelled
   `release/user-notes`, in the milestone; a draft PR when the check still fails.
5. PR Kind treats `release-notes--*` branches as automation (no story id in the title).

## Acceptance criteria

- [x] The guard step, run against the live repo, stops while R1 is open (Release PR event) and when
      R1 has no done feature/fix stories (manual run)
- [x] `scripts/test_pr_kind.py` covers the `release-notes--` skip
- [ ] Owner step: once R1 has done feature/fix stories, run *Draft user release notes* by hand from the
      Actions tab and review the PR it opens (close it if it is only a test)
