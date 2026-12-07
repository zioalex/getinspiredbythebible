---
id: BITB-388
status: in-review
priority: P2
kind: chore
size: S
created: 2026-12-07
prs: [1387]
depends_on: [BITB-378]
---

# BITB-388: User What's New Must Announce Only What Shipped Since the Last Release

## User story

As the **owner**, I want the drafted What's New to describe what users actually get in this
release, not fixes they already received in an earlier one, so the popup is true and nothing is
announced twice.

## Problem

Observed 2026-12-07 on the first manual run of *Draft user release notes* (BITB-378):

- It drafted "What's New for v1.63.1" from the *done* stories of milestone R1. BITB-203 and
  BITB-204 were done, but their code had shipped in **1.63.0** (#1336); a bookkeeping PR (#1374)
  had only just marked them done. v1.63.1 itself contained no user-facing change at all, yet a
  PR (#1378) announced the old fix as new. The owner caught it in review.
- The same milestone-only selection missed what 1.63.0 really shipped for users (Android read-aloud
  no longer hangs, share images in 11 languages, SEO fixes), because those stories carry no
  milestone.

`release_notes.py user` selects by story **status and milestone**, never by **when the work
shipped**. A milestone spans several releases (hotfixes, partial releases), so a done story is
re-announced every time.

## Requirements

1. `release_notes.py user --release X.Y.Z` lists the done `feature`/`fix` stories that have a PR
   merged to `main` after the previous release tag (`v*`, highest below X.Y.Z) and, when the tag
   `vX.Y.Z` already exists, no later than it. The PR numbers come from the `(#N)` suffix of the
   squash-merge subjects in that git range and are matched against the story's `prs` front matter.
2. The milestone is optional: without `--milestone` every milestone (and none) is eligible, so
   user-visible stories outside the open milestone are not missed. With `--milestone` the list is
   narrowed to it, as before. The old `--milestone`-only form still works.
3. A release with no such story prints nothing useful for users, so the workflow stops without
   opening a PR (the app then shows no popup and Play says "Bug fixes and improvements.").
4. `.github/workflows/user-release-notes.yml` passes the release version, fetches full history and
   tags, and its PR text says which release range the notes cover.
5. Stories that are done but have no `prs`, and stories whose PR is in the release but that are not
   done, are listed as `::notice::` lines on stderr so the owner can fix the story.

## Acceptance criteria

- [x] Unit tests cover: range from tags (previous tag, existing and missing tag for the version),
      squash-subject PR parsing, a story whose PR shipped in an earlier release is excluded, one
      shipped in range is included, no milestone vs milestone, no prior tag, empty result, and a
      replay over a throwaway git history (`scripts/test_release_notes.py`).
- [x] Replayed against the real history: `--release 1.63.1` lists nothing (only #1374 is in
      v1.63.0..HEAD); `--release 1.63.0` lists BITB-203/204 (their PR #1336 is in 1.63.0, so they are
      announced for 1.63.0, never for 1.63.1) and prints a notice for BITB-299, BITB-252 and BITB-175,
      which shipped in 1.63.0 but are still `in-review`.
- [x] `docs/RELEASE_PROCESS.md` ("Writing the user What's New") describes the new selection.
- [ ] Owner step: run *Draft user release notes* for 1.63.1 once after merge; it must stop with
      "no done feature or fix stories shipped since v1.63.0" and open no PR.

## Out of scope

- The developer `CHANGELOG.md` and the GitHub Release product notes (`notes`), which stay
  milestone-based.
- Backfilling `prs` on old done stories.
