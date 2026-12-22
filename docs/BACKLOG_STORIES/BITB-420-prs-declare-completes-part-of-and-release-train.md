---
id: BITB-420
status: done
priority: P2
kind: chore
size: M
created: 2026-12-13
prs: [1416, 1420]
---

# BITB-420: Every PR Declares Completes or Part Of for Its Stories, and Its Release Train

## User story

As the owner, I want every pull request to say whether it finishes or only advances each story,
and which release it ships in, so a merged PR is never mistaken for a done story and the release
gate tells me what is really left.

## Problem (2026-12-13)

- **Merged code read as "done".** #1323 (BITB-294) and #1402 (BITB-321) built the code part of
  their stories and correctly left them open for owner steps. Their titles (`feat(infra):
  provision Azure Content Safety …`, `fix(infra): alert when the Llama Guard primary …`) read as
  finished work, and nothing in the PR said "part of". The owner saw the stories still open in
  the 1.64.0 Release PR (#1376) and took it for a bookkeeping bug.
- **Stories never updated.** #1373 completed BITB-353 but left it `in-review`; #1323 never added
  itself to BITB-294's `prs:`. `AGENTS.md` asks for both, nothing checked them.
- **Release train not declared.** A product PR could ship with no milestone, and a PR did not say
  which release it belonged to.

## Acceptance criteria

- [x] `scripts/pr_kind.py --body … --pr-number N` (run by `.github/workflows/pr-kind.yml`) fails a
      PR unless the description declares `Completes:` or `Part of:` for every story in its title,
      and only those.
- [x] A `Completes` story is `done`/`cancelled` in the PR, with no unticked acceptance criteria
      except ones marked `moved to BITB-NNN`. A `Part of` story stays open.
- [x] Each declared story lists the PR's number in `prs:`.
- [x] The description declares `Release train: R<n>` matching the stories' milestone, or `none`
      for chore/spike stories without one. A feature/nfr/fix story with no milestone fails.
- [x] Bot, release-please and user-notes PRs are skipped, as before.
- [x] The Release Gate lists, for each open story in the milestone, how many owner steps it waits
      on (`scripts/release_notes.py gate`), so "open because of owner steps" is visible.
- [x] PR template, `AGENTS.md` and `docs/backlog/LEGEND.md` describe the rule. Tests in
      `scripts/test_pr_kind.py` and `scripts/test_release_notes.py`.

## Notes

- **Owner steps stay on their story** (the `AGENTS.md` rule is unchanged): a PR that does the
  code declares `Part of`, and the story closes when the owner finishes, or when the remaining
  steps move to a follow-up story marked `moved to BITB-NNN` (as BITB-294 → BITB-418 and
  BITB-321 → BITB-419 did).
- **Open PRs from before this check** fail PR Kind on their next push or description edit until
  their description gets the new lines. Editing the description re-runs the check (`edited`
  event); no new commit is needed for the declarations. The `prs:` entry does need a commit.
- **The PR number is not known before the PR exists**, so the `prs:` entry is a one-line commit
  pushed right after opening the PR. An automatic bot commit was rejected: a push with
  `GITHUB_TOKEN` does not trigger CI, so the required checks would never run on the new head.

## Related

BITB-366, BITB-367, BITB-368, BITB-175, BITB-294, BITB-321, BITB-353, BITB-396.
