#!/usr/bin/env python3
"""Find and remove stale git worktrees (BITB-377).

Agent sessions (Claude Code, opencode, ``git worktree add`` by hand) leave worktrees behind, and
each one is a full checkout. This tool lists every linked worktree of the repository, decides for
each whether it is safe to delete, and (only with ``--apply``) removes the safe ones.

    python3 scripts/clean_worktrees.py                    # dry run: table + verdict per worktree
    python3 scripts/clean_worktrees.py --apply            # remove REMOVE/PRUNE worktrees (asks first)
    python3 scripts/clean_worktrees.py --apply --yes --delete-branches
    python3 scripts/clean_worktrees.py --under .claude/worktrees --json

Verdicts (first match wins, see ``classify``):

    KEEP    never touched: main/current checkout, locked, uncommitted changes, git operation in
            progress, commits that exist nowhere else, open PR
    REMOVE  nothing would be lost: HEAD already in the base branch, or its PR is merged and the PR's
            head commit is exactly this worktree's HEAD (this repo squash-merges, so "merged" cannot
            be read from git history alone -- hence the PR check)
    PRUNE   the directory is already gone; only git's bookkeeping entry is removed
    REVIEW  clean and pushed but not provably done (no PR, PR closed unmerged, gh unavailable, later
            commits after a merged PR). ``--include-closed`` opts the closed-unmerged case into
            REMOVE; ``--apply --review`` asks y/N/q for each REVIEW worktree, one by one;
            ``--apply --include-keep`` does the same for KEEP ones, typing the branch name when work would be lost

Safety: dry run by default; ``git worktree remove`` is never run with ``--force``; remote branches
are never deleted; local branches only with ``--delete-branches`` (``-D`` only when the work is
provably in the base branch or in a merged PR, otherwise ``-d``). Standard library only; the PR
check uses the ``gh`` CLI when it is installed and authenticated and degrades to REVIEW without it.

Exit codes: 0 ok, 1 a removal failed, 2 environment/usage error.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

KEEP, REMOVE, PRUNE, REVIEW = "KEEP", "REMOVE", "PRUNE", "REVIEW"

# git state files that mean "an operation is in progress in this worktree" (names for --git-path).
IN_PROGRESS_MARKERS = (
    "rebase-merge",
    "rebase-apply",
    "MERGE_HEAD",
    "CHERRY_PICK_HEAD",
    "REVERT_HEAD",
    "BISECT_LOG",
)


@dataclass
class PullRequest:
    number: int
    state: str  # OPEN | MERGED | CLOSED (gh's vocabulary)
    head_sha: str


# A lookup returns the PRs whose head branch is `branch`, or None when it cannot be answered.
PrLookup = Callable[[str], "list[PullRequest] | None"]


@dataclass
class Worktree:
    path: str
    head: str = ""
    branch: str | None = None  # None = detached
    locked: bool = False
    prunable: bool = False
    bare: bool = False


@dataclass
class Status:
    """Everything ``classify`` needs; pure data so the decision table is unit-testable."""

    path: str
    branch: str | None = None
    head: str = ""
    is_main: bool = False
    is_current: bool = False
    locked: bool = False
    prunable: bool = False
    dirty: int = 0
    in_progress: str = ""
    unpushed: int = 0  # commits reachable from HEAD but from no remote-tracking ref
    in_base: bool = False  # HEAD is an ancestor of the base branch
    prs: list[PullRequest] | None = field(default=None)  # None = PR lookup unavailable
    age_days: int | None = None
    size_mb: float | None = None
    action: str = KEEP
    reason: str = ""
    removable_branch_force: bool = False  # safe to `git branch -D` (work provably in base/PR)


def run(args: list[str], cwd: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=False)


def git(repo: str, *args: str) -> subprocess.CompletedProcess[str]:
    return run(["git", "-C", repo, *args])


# --- parsing ----------------------------------------------------------------------------------


def parse_worktree_list(  # noqa: C901 - flat state machine
    porcelain: str,
) -> list[Worktree]:
    """Parse ``git worktree list --porcelain`` (blocks separated by blank lines)."""
    result: list[Worktree] = []
    current: Worktree | None = None
    for line in porcelain.splitlines() + [""]:
        if not line.strip():
            if current is not None:
                result.append(current)
                current = None
            continue
        key, _, value = line.partition(" ")
        if key == "worktree":
            current = Worktree(path=value)
        elif current is None:
            continue
        elif key == "HEAD":
            current.head = value
        elif key == "branch":
            current.branch = value.removeprefix("refs/heads/")
        elif key == "bare":
            current.bare = True
        elif key == "locked":
            current.locked = True
        elif key == "prunable":
            current.prunable = True
    return result


# --- pull request lookup ----------------------------------------------------------------------


def make_gh_lookup(repo: str, gh_repo: str | None) -> PrLookup:
    """Build a ``PrLookup`` backed by ``gh pr list``; degrades to "unknown" (None) on any error."""
    state = {"disabled": shutil.which("gh") is None}

    def lookup(branch: str) -> list[PullRequest] | None:
        if state["disabled"]:
            return None
        cmd = ["gh", "pr", "list", "--head", branch, "--state", "all", "--limit", "30"]
        cmd += ["--json", "number,state,headRefOid"]
        if gh_repo:
            cmd += ["--repo", gh_repo]
        proc = run(cmd, cwd=repo)
        if proc.returncode != 0:
            state["disabled"] = True  # not authenticated / offline: stop retrying for every branch
            print(
                f"warning: gh pr list failed ({proc.stderr.strip()[:120]}); "
                "PR checks disabled, merged-PR worktrees will be marked REVIEW",
                file=sys.stderr,
            )
            return None
        try:
            rows = json.loads(proc.stdout or "[]")
            return [
                PullRequest(int(r["number"]), str(r["state"]).upper(), str(r.get("headRefOid", "")))
                for r in rows
            ]
        except (ValueError, KeyError, TypeError):
            return None

    return lookup


# --- decision ---------------------------------------------------------------------------------


def summarize_prs(st: Status) -> tuple[str, PullRequest | None]:
    """Reduce a branch's PRs to one label: OPEN > MERGED(head matches) > MERGED > CLOSED > NONE."""
    if st.prs is None:
        return "UNKNOWN", None
    for pr in st.prs:
        if pr.state == "OPEN":
            return "OPEN", pr
    for pr in st.prs:
        if pr.state == "MERGED" and pr.head_sha and pr.head_sha == st.head:
            return "MERGED", pr
    for pr in st.prs:
        if pr.state == "MERGED":
            return "MERGED-STALE", pr
    for pr in st.prs:
        if pr.state == "CLOSED":
            return "CLOSED", pr
    return "NONE", None


def classify(  # noqa: C901 - flat first-match decision table
    st: Status, include_closed: bool = False
) -> None:
    """Set ``st.action`` / ``st.reason`` / ``st.removable_branch_force`` (first matching rule wins)."""
    pr_kind, pr = summarize_prs(st)
    tag = f"PR #{pr.number}" if pr else ""

    def decide(action: str, reason: str, force_branch: bool = False) -> None:
        st.action, st.reason, st.removable_branch_force = action, reason, force_branch

    if st.is_main:
        return decide(KEEP, "main checkout")
    if st.is_current:
        return decide(KEEP, "current working directory")
    if st.prunable:
        return decide(PRUNE, "directory is gone; stale git entry only")
    if st.locked:
        return decide(KEEP, "locked (git worktree unlock to allow removal)")
    if st.dirty:
        return decide(KEEP, f"{st.dirty} uncommitted/untracked path(s)")
    if st.in_progress:
        return decide(KEEP, f"{st.in_progress} in progress")
    if st.in_base:
        return decide(REMOVE, "HEAD already contained in the base branch", force_branch=True)
    if pr_kind == "MERGED":
        return decide(REMOVE, f"{tag} merged; its head commit is this HEAD", force_branch=True)
    if st.unpushed:
        extra = f" ({tag} {pr_kind.lower()})" if pr else ""
        return decide(KEEP, f"{st.unpushed} commit(s) exist on no remote{extra}")
    if pr_kind == "OPEN":
        return decide(KEEP, f"{tag} still open")
    if pr_kind == "MERGED-STALE":
        return decide(REVIEW, f"{tag} merged but this branch has later commits (pushed)")
    if pr_kind == "CLOSED":
        if include_closed:
            return decide(REMOVE, f"{tag} closed unmerged; work is pushed")
        return decide(REVIEW, f"{tag} closed unmerged; work is pushed")
    if pr_kind == "UNKNOWN":
        return decide(REVIEW, "pushed, but PR state unknown (gh unavailable or detached HEAD)")
    return decide(REVIEW, "pushed, no PR found")


# --- gathering --------------------------------------------------------------------------------


def detect_base(repo: str, explicit: str | None) -> str:
    if explicit:
        return explicit
    proc = git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    return proc.stdout.strip() if proc.returncode == 0 and proc.stdout.strip() else "origin/main"


def in_progress_op(path: str) -> str:
    for marker in IN_PROGRESS_MARKERS:
        proc = git(path, "rev-parse", "--git-path", marker)
        if proc.returncode != 0:
            continue
        p = proc.stdout.strip()
        if not os.path.isabs(p):
            p = os.path.join(path, p)
        if os.path.exists(p):
            return marker.removesuffix("_HEAD").replace("-", " ").lower()
    return ""


def dir_size_mb(path: str) -> float | None:
    proc = run(["du", "-sk", path])
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    try:
        return int(proc.stdout.split()[0]) / 1024
    except ValueError:
        return None


def gather(
    repo: str,
    base: str,
    lookup: PrLookup,
    under: Path | None,
    sizes: bool,
    include_closed: bool,
) -> list[Status]:
    listing = git(repo, "worktree", "list", "--porcelain")
    if listing.returncode != 0:
        raise SystemExit(f"error: git worktree list failed: {listing.stderr.strip()}")
    worktrees = parse_worktree_list(listing.stdout)
    cwd = os.path.realpath(os.getcwd())
    out: list[Status] = []
    for index, wt in enumerate(worktrees):
        if wt.bare:
            continue
        real = os.path.realpath(wt.path)
        if under is not None and not (index > 0 and _is_under(real, under)):
            continue
        st = Status(
            path=wt.path,
            branch=wt.branch,
            head=wt.head,
            is_main=index == 0,
            is_current=cwd == real or cwd.startswith(real + os.sep),
            locked=wt.locked,
            prunable=wt.prunable,
        )
        if not st.prunable and os.path.isdir(wt.path):
            st.dirty = len(
                [ln for ln in git(wt.path, "status", "--porcelain").stdout.splitlines() if ln]
            )
            st.in_progress = in_progress_op(wt.path)
            st.unpushed = _count(git(repo, "rev-list", "--count", wt.head, "--not", "--remotes"))
            st.in_base = git(repo, "merge-base", "--is-ancestor", wt.head, base).returncode == 0
            ts = git(wt.path, "log", "-1", "--format=%ct").stdout.strip()
            st.age_days = int((time.time() - int(ts)) // 86400) if ts.isdigit() else None
            if sizes:
                st.size_mb = dir_size_mb(wt.path)
            if wt.branch and not st.in_base:  # skip the network call when the answer cannot matter
                st.prs = lookup(wt.branch)
            elif not wt.branch:
                st.prs = None
        classify(st, include_closed)
        out.append(st)
    return out


def _count(proc: subprocess.CompletedProcess[str]) -> int:
    try:
        return int(proc.stdout.strip())
    except ValueError:
        return 0


def _is_under(path: str, root: Path) -> bool:
    root_s = os.path.realpath(root)
    return path == root_s or path.startswith(root_s + os.sep)


# --- output -----------------------------------------------------------------------------------


def short_path(path: str, repo: str) -> str:
    """Path relative to the repo when inside it, ``~/...`` when under HOME, else unchanged."""
    for root, prefix in ((repo, ""), (str(Path.home()), "~/")):
        try:
            return prefix + str(Path(path).relative_to(root))
        except ValueError:
            continue
    return path


def render_table(statuses: list[Status], repo: str) -> str:
    rows = [("ACTION", "WORKTREE", "BRANCH", "AGE", "SIZE", "REASON")]
    for st in statuses:
        age = "-" if st.age_days is None else f"{st.age_days}d"
        size = "-" if st.size_mb is None else f"{st.size_mb:.0f}M"
        rows.append(
            (st.action, short_path(st.path, repo), st.branch or "(detached)", age, size, st.reason)
        )
    widths = [max(len(r[i]) for r in rows) for i in range(5)]
    return "\n".join("  ".join(r[i].ljust(widths[i]) for i in range(5)) + "  " + r[5] for r in rows)


def summary(statuses: list[Status]) -> str:
    counts = {a: sum(1 for s in statuses if s.action == a) for a in (REMOVE, PRUNE, REVIEW, KEEP)}
    freed = sum(s.size_mb or 0 for s in statuses if s.action == REMOVE)
    text = ", ".join(f"{n} {a}" for a, n in counts.items())
    return text + (f" (about {freed:.0f} MB reclaimable)" if freed else "")


# --- applying ---------------------------------------------------------------------------------


def remove_worktree(
    repo: str, st: Status, delete_branches: bool, force: bool = False
) -> str | None:
    """``git worktree remove`` plus optional local branch delete; error message or None.

    ``force`` is only ever set for a KEEP worktree whose uncommitted state the user just
    acknowledged by typing its name; the automatic REMOVE path never forces.
    """
    proc = git(repo, "worktree", "remove", *(["--force"] if force else []), st.path)
    if proc.returncode != 0:
        return proc.stderr.strip() or "git worktree remove failed"
    print(f"removed worktree {st.path}")
    if delete_branches and st.branch:
        flag = "-D" if st.removable_branch_force else "-d"
        bp = git(repo, "branch", flag, st.branch)
        msg = "deleted" if bp.returncode == 0 else f"kept ({bp.stderr.strip()[:100]})"
        print(f"  local branch {st.branch}: {msg}")
    return None


def apply_removals(
    repo: str, statuses: list[Status], delete_branches: bool
) -> list[tuple[str, str]]:
    """Remove REMOVE worktrees and prune PRUNE entries; returns (path, error) failures."""
    failures: list[tuple[str, str]] = []
    for st in statuses:
        if st.action == REMOVE:
            err = remove_worktree(repo, st, delete_branches)
            if err:
                failures.append((st.path, err))
    if any(s.action in (PRUNE, REMOVE) for s in statuses):
        git(repo, "worktree", "prune")
    return failures


def removable_keep(st: Status) -> bool:
    """KEEP worktrees the user may still choose to delete: never main, current or locked."""
    return st.action == KEEP and not (st.is_main or st.is_current or st.locked or st.prunable)


def confirm_token(st: Status) -> str | None:
    """Name the user must type for a removal that can destroy work, else None (plain y/N)."""
    if st.dirty or st.in_progress or (st.branch is None and st.unpushed):
        return st.branch or os.path.basename(st.path.rstrip("/"))
    return None


def describe_risk(repo: str, base: str, st: Status) -> None:
    if st.dirty:
        lines = git(st.path, "status", "--short").stdout.splitlines()
        print(f"!! {len(lines)} uncommitted/untracked path(s) will be DELETED with the directory:")
        print("\n".join(f"   {ln}" for ln in lines[:10]) + ("\n   ..." if len(lines) > 10 else ""))
    if st.in_progress:
        print(f"!! a {st.in_progress} is in progress; it will be abandoned.")
    if st.unpushed:
        lost = git(repo, "log", "--oneline", "-5", st.head, "--not", "--remotes").stdout.strip()
        print(f"!! {st.unpushed} commit(s) exist on no remote (newest 5):\n{lost}")
        if st.branch:
            print(
                f"   They stay on local branch '{st.branch}' (--delete-branches uses -d, which refuses)."
            )
        else:
            print("   Detached HEAD: after removal they are only reachable through the reflog.")


def interactive_removals(  # noqa: C901 - one linear prompt loop
    repo: str,
    base: str,
    rows: list[Status],
    delete_branches: bool,
    ask: Callable[[str], str] | None = None,
) -> list[tuple[str, str]]:
    """Walk REVIEW/KEEP worktrees one by one; every removal needs its own explicit answer.

    REVIEW rows are clean and pushed: ``y`` is enough. KEEP rows may hold work that cannot be
    recovered, so they get a risk summary and (when files or an operation would be lost) the user
    must type the branch name; the removal then uses ``--force``. ``q`` stops the whole walk.
    """
    raw_prompt = ask or input  # resolved at call time so tests can patch builtins.input

    def prompt(text: str) -> str:
        try:
            return raw_prompt(text)
        except (EOFError, KeyboardInterrupt):  # closed stdin / Ctrl-C: stop, never remove
            print()
            return "q"

    failures: list[tuple[str, str]] = []
    for st in rows:
        ahead = git(repo, "log", "--oneline", "-5", f"{base}..{st.head}").stdout.strip()
        print(f"\n--- {st.action}: {st.path}")
        print(f"branch: {st.branch or '(detached)'}   age: {st.age_days}d   reason: {st.reason}")
        print(f"commits beyond {base} (newest 5):\n{ahead or '  (none)'}")
        token = confirm_token(st)
        if st.action == KEEP:
            describe_risk(repo, base, st)
        else:
            print(
                "The pushed work stays on the remote branch; only this local checkout is removed."
            )
        if token:
            answer = prompt(f"Type '{token}' to remove it anyway, q to stop, Enter to keep: ")
            if answer.strip() == "q":
                print("Stopped; remaining worktrees left alone.")
                break
            if answer.strip() != token:
                print("kept")
                continue
        else:
            answer = prompt("Remove this worktree? [y/N/q] ").strip().lower()
            if answer == "q":
                print("Stopped; remaining worktrees left alone.")
                break
            if answer != "y":
                print("kept")
                continue
        err = remove_worktree(repo, st, delete_branches, force=bool(token))
        if err:
            failures.append((st.path, err))
    git(repo, "worktree", "prune")
    return failures


# --- main -------------------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="List and safely remove stale git worktrees (dry run unless --apply).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Verdicts", 1)[0] if __doc__ else None,
    )
    p.add_argument("--repo", default=".", help="any path inside the repository (default: .)")
    p.add_argument(
        "--base", help="base branch to compare against (default: origin/HEAD, origin/main)"
    )
    p.add_argument(
        "--under", help="only consider worktrees below this directory (e.g. .claude/worktrees)"
    )
    p.add_argument(
        "--apply", action="store_true", help="remove REMOVE worktrees and prune dead entries"
    )
    p.add_argument(
        "--yes", "-y", action="store_true", help="do not ask for confirmation with --apply"
    )
    p.add_argument(
        "--delete-branches",
        action="store_true",
        help="also delete the local branch of removed worktrees",
    )
    p.add_argument(
        "--review",
        action="store_true",
        help="with --apply, also walk through REVIEW worktrees and ask y/N/q for each one "
        "(always interactive: --yes does not skip these prompts)",
    )
    p.add_argument(
        "--include-keep",
        action="store_true",
        help="with --apply, also ask about KEEP worktrees (dirty, unpushed, open PR, ...), one by "
        "one with a risk summary; work that would be lost needs the branch name typed. The main "
        "checkout, the current directory and locked worktrees are never offered",
    )
    p.add_argument(
        "--include-closed",
        action="store_true",
        help="treat pushed work whose PR was closed unmerged as REMOVE",
    )
    p.add_argument(
        "--no-fetch",
        action="store_true",
        help="skip 'git fetch origin --prune' (remote refs may be stale)",
    )
    p.add_argument(
        "--no-gh",
        action="store_true",
        help="skip the GitHub PR check (merged-PR worktrees become REVIEW)",
    )
    p.add_argument("--gh-repo", help="OWNER/REPO for gh when it cannot be inferred from the remote")
    p.add_argument(
        "--sizes",
        action="store_true",
        help="measure each worktree's disk usage (slow with node_modules)",
    )
    p.add_argument("--json", action="store_true", help="machine-readable output (implies dry run)")
    return p


def main(  # noqa: C901 - linear CLI flow
    argv: list[str] | None = None, pr_lookup: PrLookup | None = None
) -> int:
    args = build_parser().parse_args(argv)
    if (args.review or args.include_keep) and not args.apply:
        print("error: --review/--include-keep only make sense with --apply", file=sys.stderr)
        return 2
    top = run(["git", "-C", args.repo, "rev-parse", "--show-toplevel"])
    if top.returncode != 0:
        print(f"error: {args.repo} is not inside a git repository", file=sys.stderr)
        return 2
    repo = top.stdout.strip()

    if not args.no_fetch:
        fetch = git(repo, "fetch", "origin", "--prune", "--quiet")
        if fetch.returncode != 0:
            print(
                f"error: git fetch failed ({fetch.stderr.strip()[:200]}).\n"
                "Stale remote refs can make unpushed work look pushed; rerun with --no-fetch "
                "only if you accept that.",
                file=sys.stderr,
            )
            return 2

    base = detect_base(repo, args.base)
    if git(repo, "rev-parse", "--verify", "--quiet", base).returncode != 0:
        print(f"error: base ref {base} not found (use --base)", file=sys.stderr)
        return 2

    if pr_lookup is not None:
        lookup = pr_lookup
    elif args.no_gh:
        lookup = lambda _branch: None  # noqa: E731
    else:
        lookup = make_gh_lookup(repo, args.gh_repo)

    under = Path(args.under).expanduser().resolve() if args.under else None
    statuses = gather(repo, base, lookup, under, args.sizes, args.include_closed)

    if args.json:
        print(json.dumps([asdict(s) for s in statuses], indent=2))
        return 0

    if not statuses:
        print("No linked worktrees found.")
        return 0
    print(f"base: {base}\n")
    print(render_table(statuses, repo))
    print(f"\n{summary(statuses)}")

    todo = [s for s in statuses if s.action in (REMOVE, PRUNE)]
    review = [s for s in statuses if s.action == REVIEW] if args.review else []
    review += [s for s in statuses if removable_keep(s)] if args.include_keep else []
    if not args.apply:
        if todo or review:
            print(
                "\nDry run. Re-run with --apply to remove REMOVE/PRUNE entries "
                "(add --delete-branches to drop their local branches, --review / --include-keep to be asked "
                "about REVIEW / KEEP worktrees one by one)."
            )
        return 0
    if not todo and not review:
        print("\nNothing to remove.")
        return 0
    interactive = sys.stdin.isatty()
    if review and not interactive:
        print(
            "error: --review/--include-keep ask per worktree and need a terminal", file=sys.stderr
        )
        return 2
    if todo and not args.yes:
        if not interactive:
            print("error: --apply needs --yes when stdin is not a terminal", file=sys.stderr)
            return 2
        if input(f"\nRemove/prune {len(todo)} worktree(s)? [y/N] ").strip().lower() != "y":
            print("Aborted.")
            return 0
    failures = apply_removals(repo, statuses, args.delete_branches) if todo else []
    if review:
        failures += interactive_removals(repo, base, review, args.delete_branches)
    for path, err in failures:
        print(f"FAILED {path}: {err}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
