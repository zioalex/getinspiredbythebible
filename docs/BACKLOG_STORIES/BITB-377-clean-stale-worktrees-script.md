---
id: BITB-377
status: in-review
priority: P3
kind: chore
size: S
created: 2026-11-28
prs: [1356]
---

# BITB-377: Script to find and remove stale git worktrees

## Problem

Agent sessions (Claude Code's own worktree feature, opencode, hand-made `git worktree add`) leave a
full checkout behind each time. On the owner's machine `.claude/worktrees` had accumulated a large
number of them, and deciding which were safe to delete meant running `git status`, `git log` and a
PR lookup by hand per worktree. Because this repo squash-merges, "is the branch merged?" cannot be
answered from git history alone: the squashed commit on `main` is not an ancestor of the branch, so
a plain `git branch --merged` reports finished work as unmerged.

## Requirements

- `scripts/clean_worktrees.py` (stdlib only; `make clean-worktrees ARGS="..."`) lists every linked
  worktree with a verdict: `KEEP`, `REMOVE`, `PRUNE` or `REVIEW`.
- Dry run by default; `--apply` removes `REMOVE` worktrees (`git worktree remove`, never `--force`) and
  prunes dead entries; it asks for confirmation unless `--yes`, and refuses without `--yes` when stdin
  is not a terminal.
- `REMOVE` only when nothing can be lost: clean tree, no operation in progress, not locked, not the
  main or current checkout, and either HEAD is already in the base branch or the branch's PR is
  merged **and the PR's head commit equals this worktree's HEAD** (so a branch name reused after a
  merge keeps its new commits).
- Commits that exist on no remote, uncommitted or untracked files, locked worktrees and open PRs are
  always `KEEP`. Pushed work with no PR, a closed PR, or a merged PR with later commits is `REVIEW`
  (`--include-closed` opts the closed-unmerged case into `REMOVE`).
- The PR check uses `gh pr list --head <branch> --state all`; without an authenticated `gh` it degrades to
  `REVIEW` with a warning. `--no-gh` skips it.
- `git fetch origin --prune` runs first, and a failed fetch aborts (stale remote refs can make
  unpushed work look pushed) unless `--no-fetch` is given.
- `--apply --review` walks `REVIEW` worktrees one by one with a `[y/N/q]` prompt each (branch, reason and
  newest commits shown); always interactive, `--yes` does not skip it, branch delete is `-d` only.
- `--apply --include-keep` does the same for `KEEP` worktrees, with a risk summary first (uncommitted paths,
  commits on no remote, operation in progress). Work that would be lost needs the branch name typed and
  only then uses `git worktree remove --force`; main, current and locked worktrees are never offered;
  EOF/Ctrl-C stops without removing.
- Options: `--under DIR` (e.g. `.claude/worktrees`), `--delete-branches` (`-D` only when the work is
  provably in base or a merged PR, otherwise `-d`; remote branches are never touched), `--sizes`,
  `--json`, `--base`, `--repo`, `--gh-repo`.
- Documented in `docs/CONTRIBUTING.md` and referenced from `AGENTS.md` -> *Git Worktree Pattern*.

## Acceptance criteria

- [x] `scripts/test_clean_worktrees.py`: parametrized decision table plus end-to-end runs against real
  throwaway git repositories (merged, dirty, unpushed, squash-merged via a fake PR lookup, locked,
  missing directory, current directory, `--under`, fetch failure, non-TTY `--apply`).
- [x] Makefile target classified in `scripts/make_target_audit.json`.
- [ ] Owner step: run `make clean-worktrees ARGS="--under .claude/worktrees"` on the machine that has the
  accumulated worktrees (needs `gh auth login` for the PR check), review the table, then `--apply`.

## Out of scope

- Removing remote branches, or git stashes (stashes are repository-wide, not per worktree).
- Running automatically from a hook or schedule.
- Regenerating `docs/MAKE_TARGET_AUDIT.md`: BITB-376 owns the stale report (see its notes on why a
  regeneration is not idempotent today).
