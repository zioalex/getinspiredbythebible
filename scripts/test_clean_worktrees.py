#!/usr/bin/env python3
"""Offline tests for scripts/clean_worktrees.py (BITB-377).

Two layers: the pure decision table (``classify``) is exercised parametrically, and the whole tool
runs against REAL throwaway git repositories (a bare "origin", a clone and linked worktrees) with a
fake PR lookup standing in for ``gh``. No network and no repository state of this checkout is used.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "clean_worktrees", _SCRIPTS_DIR / "clean_worktrees.py"
)
assert _spec is not None and _spec.loader is not None
mod = importlib.util.module_from_spec(_spec)
sys.modules["clean_worktrees"] = mod  # dataclass annotations resolve via sys.modules
_spec.loader.exec_module(mod)

PR = mod.PullRequest
HEAD = "a" * 40


def status(**kw: object) -> object:
    base = {"path": "/w/x", "branch": "feat/x", "head": HEAD, "prs": []}
    return mod.Status(**{**base, **kw})


# --- classify: the decision table ----------------------------------------------------------


@pytest.mark.parametrize(
    ("kw", "closed", "action", "needle"),
    [
        pytest.param({"is_main": True}, False, "KEEP", "main", id="main checkout"),
        pytest.param({"is_current": True}, False, "KEEP", "current", id="current directory"),
        pytest.param({"prunable": True}, False, "PRUNE", "gone", id="directory already gone"),
        pytest.param({"locked": True}, False, "KEEP", "locked", id="locked"),
        pytest.param({"dirty": 3}, False, "KEEP", "3 uncommitted", id="dirty"),
        pytest.param({"in_progress": "rebase merge"}, False, "KEEP", "in progress", id="rebase"),
        pytest.param({"in_base": True}, False, "REMOVE", "base branch", id="ancestor of base"),
        pytest.param(
            {"dirty": 1, "in_base": True}, False, "KEEP", "uncommitted", id="dirty beats merged"
        ),
        pytest.param(
            {"unpushed": 2, "prs": [PR(7, "MERGED", HEAD)]},
            False,
            "REMOVE",
            "#7 merged",
            id="squash-merged: PR head equals HEAD",
        ),
        pytest.param(
            {"unpushed": 2, "prs": [PR(7, "MERGED", "b" * 40)]},
            False,
            "KEEP",
            "2 commit",
            id="branch reused after merge: later unpushed commits survive",
        ),
        pytest.param({"unpushed": 1, "prs": []}, False, "KEEP", "no remote", id="unpushed, no PR"),
        pytest.param({"prs": [PR(9, "OPEN", HEAD)]}, False, "KEEP", "#9 still open", id="open PR"),
        pytest.param(
            {"prs": [PR(7, "MERGED", "b" * 40)]},
            False,
            "REVIEW",
            "later commits",
            id="merged PR, newer pushed commits",
        ),
        pytest.param({"prs": [PR(5, "CLOSED", HEAD)]}, False, "REVIEW", "closed", id="closed PR"),
        pytest.param(
            {"prs": [PR(5, "CLOSED", HEAD)]}, True, "REMOVE", "closed", id="closed + opt-in"
        ),
        pytest.param({"prs": []}, False, "REVIEW", "no PR", id="pushed without a PR"),
        pytest.param({"prs": None}, False, "REVIEW", "unknown", id="gh unavailable"),
        pytest.param(
            {"prs": [PR(1, "MERGED", "c" * 40), PR(2, "OPEN", HEAD)]},
            False,
            "KEEP",
            "#2 still open",
            id="open PR wins over an old merged one",
        ),
    ],
)
def test_classify(kw: dict, closed: bool, action: str, needle: str) -> None:
    st = status(**kw)
    mod.classify(st, include_closed=closed)
    assert st.action == action, st.reason
    assert needle in st.reason


def test_force_branch_delete_only_when_work_is_provably_merged() -> None:
    merged = status(prs=[PR(7, "MERGED", HEAD)])
    mod.classify(merged)
    assert merged.removable_branch_force is True
    closed = status(prs=[PR(5, "CLOSED", HEAD)])
    mod.classify(closed, include_closed=True)
    assert closed.action == "REMOVE" and closed.removable_branch_force is False


def test_parse_worktree_list_porcelain() -> None:
    text = (
        "worktree /r\nHEAD " + HEAD + "\nbranch refs/heads/main\n\n"
        "worktree /r/.claude/worktrees/a\nHEAD " + HEAD + "\nbranch refs/heads/claude/a\nlocked\n\n"
        "worktree /gone\nHEAD " + HEAD + "\ndetached\nprunable gitdir file points to missing\n"
    )
    wts = mod.parse_worktree_list(text)
    assert [w.path for w in wts] == ["/r", "/r/.claude/worktrees/a", "/gone"]
    assert wts[0].branch == "main" and not wts[0].locked
    assert wts[1].branch == "claude/a" and wts[1].locked
    assert wts[2].branch is None and wts[2].prunable


# --- end to end against real git ----------------------------------------------------------

_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}


def git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, **_ENV},
    )
    return proc.stdout.strip()


def commit(cwd: Path, name: str) -> str:
    (cwd / name).write_text(name)
    git(cwd, "add", name)
    git(cwd, "commit", "-q", "-m", name)
    return git(cwd, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for k, v in _ENV.items():
        monkeypatch.setenv(k, v)
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    main = tmp_path / "main"
    subprocess.run(["git", "clone", "-q", str(origin), str(main)], check=True, capture_output=True)
    git(main, "checkout", "-q", "-B", "main")
    commit(main, "base")
    git(main, "push", "-q", "-u", "origin", "main")
    git(main, "remote", "set-head", "origin", "main")
    return main


def add_worktree(repo: Path, tmp_path: Path, name: str) -> Path:
    path = tmp_path / "wt" / name
    git(repo, "worktree", "add", "-q", "-b", name, str(path), "main")
    return path


def run_tool(repo: Path, tmp_path: Path, monkeypatch, lookup=None, extra=()) -> list[dict]:
    monkeypatch.chdir(repo)
    out = tmp_path / "out.json"
    argv = ["--repo", str(repo), "--json", "--no-gh", *extra]
    code = _capture(argv, lookup, out)
    assert code == 0
    return json.loads(out.read_text())


def _capture(argv: list[str], lookup, out: Path) -> int:
    import contextlib
    import io

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = mod.main(argv, pr_lookup=lookup)
    out.write_text(buf.getvalue())
    return code


def by_branch(rows: list[dict]) -> dict[str, dict]:
    return {r["branch"]: r for r in rows if r["branch"]}


def test_end_to_end_verdicts(repo: Path, tmp_path: Path, monkeypatch) -> None:
    merged = add_worktree(repo, tmp_path, "merged")  # no commits: HEAD is in main
    dirty = add_worktree(repo, tmp_path, "dirty")
    (dirty / "scratch.txt").write_text("wip")
    local_only = add_worktree(repo, tmp_path, "local-only")
    commit(local_only, "unpushed.txt")
    squashed = add_worktree(repo, tmp_path, "squashed")  # pushed, deleted remote, "squash-merged"
    squashed_sha = commit(squashed, "squashed.txt")
    locked = add_worktree(repo, tmp_path, "locked")
    git(repo, "worktree", "lock", str(locked))
    gone = add_worktree(repo, tmp_path, "gone")
    subprocess.run(["rm", "-rf", str(gone)], check=True)
    pushed = add_worktree(repo, tmp_path, "pushed-no-pr")
    commit(pushed, "p.txt")
    git(pushed, "push", "-q", "-u", "origin", "pushed-no-pr")

    prs = {"squashed": [PR(42, "MERGED", squashed_sha)]}
    rows = by_branch(run_tool(repo, tmp_path, monkeypatch, lookup=lambda b: prs.get(b, [])))

    assert rows["main"]["action"] == "KEEP"
    assert rows["merged"]["action"] == "REMOVE"
    assert rows["dirty"]["action"] == "KEEP" and "uncommitted" in rows["dirty"]["reason"]
    assert rows["local-only"]["action"] == "KEEP" and "no remote" in rows["local-only"]["reason"]
    assert rows["squashed"]["action"] == "REMOVE" and "#42" in rows["squashed"]["reason"]
    assert rows["locked"]["action"] == "KEEP" and "locked" in rows["locked"]["reason"]
    assert rows["gone"]["action"] == "PRUNE"
    assert rows["pushed-no-pr"]["action"] == "REVIEW"
    assert merged.exists()  # a dry run changes nothing


def test_apply_removes_only_safe_worktrees_and_branches(
    repo: Path, tmp_path: Path, monkeypatch
) -> None:
    safe = add_worktree(repo, tmp_path, "safe")
    squashed = add_worktree(repo, tmp_path, "squashed")
    sha = commit(squashed, "s.txt")
    dirty = add_worktree(repo, tmp_path, "dirty")
    (dirty / "wip").write_text("x")
    local_only = add_worktree(repo, tmp_path, "local-only")
    commit(local_only, "l.txt")

    monkeypatch.chdir(repo)
    prs = {"squashed": [PR(1, "MERGED", sha)]}
    code = mod.main(
        ["--repo", str(repo), "--no-gh", "--apply", "--yes", "--delete-branches"],
        pr_lookup=lambda b: prs.get(b, []),
    )
    assert code == 0
    assert not safe.exists() and not squashed.exists()
    assert dirty.exists() and local_only.exists()  # never touched
    branches = git(repo, "branch", "--format=%(refname:short)").split()
    assert "safe" not in branches and "squashed" not in branches  # -D allowed: PR merged
    assert "dirty" in branches and "local-only" in branches


def test_apply_prunes_missing_directory(repo: Path, tmp_path: Path, monkeypatch) -> None:
    gone = add_worktree(repo, tmp_path, "gone")
    subprocess.run(["rm", "-rf", str(gone)], check=True)
    monkeypatch.chdir(repo)
    assert mod.main(["--repo", str(repo), "--no-gh", "--apply", "--yes"]) == 0
    assert "gone" not in git(repo, "worktree", "list")
    assert "gone" in git(repo, "branch", "--format=%(refname:short)").split()  # branch kept


def test_dry_run_is_default_and_apply_needs_yes_without_tty(
    repo: Path, tmp_path: Path, monkeypatch
) -> None:
    wt = add_worktree(repo, tmp_path, "safe")
    monkeypatch.chdir(repo)
    assert mod.main(["--repo", str(repo), "--no-gh"]) == 0
    assert wt.exists()
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert mod.main(["--repo", str(repo), "--no-gh", "--apply"]) == 2
    assert wt.exists()


def test_under_filter_limits_scope(repo: Path, tmp_path: Path, monkeypatch) -> None:
    add_worktree(repo, tmp_path, "inside")
    other = tmp_path / "elsewhere" / "outside"
    git(repo, "worktree", "add", "-q", "-b", "outside", str(other), "main")
    rows = by_branch(run_tool(repo, tmp_path, monkeypatch, extra=["--under", str(tmp_path / "wt")]))
    assert set(rows) == {"inside"}


def test_current_worktree_is_never_removed(repo: Path, tmp_path: Path, monkeypatch) -> None:
    wt = add_worktree(repo, tmp_path, "mine")
    monkeypatch.chdir(wt)
    out = tmp_path / "o.json"
    assert _capture(["--repo", str(wt), "--json", "--no-gh"], None, out) == 0
    rows = by_branch(json.loads(out.read_text()))
    assert rows["mine"]["action"] == "KEEP" and "current" in rows["mine"]["reason"]


def test_fetch_failure_aborts_unless_no_fetch(repo: Path, tmp_path: Path, monkeypatch) -> None:
    git(repo, "remote", "set-url", "origin", str(tmp_path / "does-not-exist.git"))
    monkeypatch.chdir(repo)
    assert mod.main(["--repo", str(repo), "--no-gh"]) == 2
    assert mod.main(["--repo", str(repo), "--no-gh", "--no-fetch"]) == 0


def test_not_a_repository_is_an_environment_error(tmp_path: Path) -> None:
    assert mod.main(["--repo", str(tmp_path)]) == 2


def test_gh_lookup_degrades_to_unknown_when_gh_missing(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mod.shutil, "which", lambda _name: None)
    assert mod.make_gh_lookup(str(repo), None)("any-branch") is None


def test_gh_lookup_parses_gh_json(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod.shutil, "which", lambda _name: "/usr/bin/gh")
    payload = json.dumps(
        [{"number": 3, "state": "merged", "headRefOid": "abc"}, {"number": 4, "state": "OPEN"}]
    )
    seen: list[list[str]] = []

    def fake_run(cmd, cwd=None):
        seen.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, payload, "")

    monkeypatch.setattr(mod, "run", fake_run)
    prs = mod.make_gh_lookup(str(repo), "o/r")("feat/x")
    assert prs == [PR(3, "MERGED", "abc"), PR(4, "OPEN", "")]
    assert "--repo" in seen[0] and "o/r" in seen[0] and "feat/x" in seen[0]


def test_gh_failure_disables_further_calls(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod.shutil, "which", lambda _name: "/usr/bin/gh")
    calls = []

    def fake_run(cmd, cwd=None):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, "", "not logged in")

    monkeypatch.setattr(mod, "run", fake_run)
    lookup = mod.make_gh_lookup(str(repo), None)
    assert lookup("a") is None and lookup("b") is None
    assert len(calls) == 1


# --- --review: per-worktree confirmation for REVIEW rows -------------------------------------


def _pushed_no_pr(repo: Path, tmp_path: Path, name: str) -> Path:
    wt = add_worktree(repo, tmp_path, name)
    commit(wt, f"{name}.txt")
    git(wt, "push", "-q", "-u", "origin", name)
    return wt


def _answers(monkeypatch: pytest.MonkeyPatch, replies: list[str]) -> list[str]:
    asked: list[str] = []

    def fake_input(prompt: str = "") -> str:
        asked.append(prompt)
        return replies.pop(0)

    monkeypatch.setattr("builtins.input", fake_input)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    return asked


def test_review_asks_for_every_worktree_and_removes_only_the_yes(
    repo: Path, tmp_path: Path, monkeypatch
) -> None:
    yes = _pushed_no_pr(repo, tmp_path, "aaa-yes")
    no = _pushed_no_pr(repo, tmp_path, "bbb-no")
    blank = _pushed_no_pr(repo, tmp_path, "ccc-blank")
    monkeypatch.chdir(repo)
    asked = _answers(monkeypatch, ["y", "n", ""])
    code = mod.main(["--repo", str(repo), "--no-gh", "--apply", "--review", "--yes"])
    assert code == 0
    assert len(asked) == 3  # --yes does not skip the per-worktree prompts
    assert not yes.exists() and no.exists() and blank.exists()
    assert "origin/aaa-yes" in git(repo, "branch", "-r", "--format=%(refname:short)")  # remote kept


def test_review_quit_stops_and_leaves_the_rest(repo: Path, tmp_path: Path, monkeypatch) -> None:
    first = _pushed_no_pr(repo, tmp_path, "aaa")
    second = _pushed_no_pr(repo, tmp_path, "bbb")
    monkeypatch.chdir(repo)
    asked = _answers(monkeypatch, ["q"])
    assert mod.main(["--repo", str(repo), "--no-gh", "--apply", "--review"]) == 0
    assert len(asked) == 1 and first.exists() and second.exists()


def test_review_never_touches_keep_rows(repo: Path, tmp_path: Path, monkeypatch) -> None:
    dirty = _pushed_no_pr(repo, tmp_path, "dirty")
    (dirty / "wip.txt").write_text("x")
    local_only = add_worktree(repo, tmp_path, "local-only")
    commit(local_only, "l.txt")
    monkeypatch.chdir(repo)
    asked = _answers(monkeypatch, [])
    assert mod.main(["--repo", str(repo), "--no-gh", "--apply", "--review"]) == 0
    assert asked == []  # nothing is REVIEW, so nothing is asked
    assert dirty.exists() and local_only.exists()


def test_review_with_delete_branches_uses_safe_delete(
    repo: Path, tmp_path: Path, monkeypatch
) -> None:
    _pushed_no_pr(repo, tmp_path, "feat")
    monkeypatch.chdir(repo)
    _answers(monkeypatch, ["y"])
    argv = ["--repo", str(repo), "--no-gh", "--apply", "--review", "--delete-branches"]
    assert mod.main(argv) == 0
    # pushed + up to date with its upstream, so the safe `branch -d` is allowed to delete it
    assert "feat" not in git(repo, "branch", "--format=%(refname:short)").split()


def test_review_needs_apply_and_a_terminal(repo: Path, tmp_path: Path, monkeypatch) -> None:
    wt = _pushed_no_pr(repo, tmp_path, "feat")
    monkeypatch.chdir(repo)
    assert mod.main(["--repo", str(repo), "--no-gh", "--review"]) == 2
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert mod.main(["--repo", str(repo), "--no-gh", "--apply", "--review", "--yes"]) == 2
    assert wt.exists()


def test_review_failure_is_reported_in_exit_code(repo: Path, tmp_path: Path, monkeypatch) -> None:
    wt = _pushed_no_pr(repo, tmp_path, "feat")
    monkeypatch.chdir(repo)
    _answers(monkeypatch, ["y"])
    real_remove = mod.remove_worktree
    monkeypatch.setattr(mod, "remove_worktree", lambda *a, **k: "boom")
    assert mod.main(["--repo", str(repo), "--no-gh", "--apply", "--review"]) == 1
    assert wt.exists()
    monkeypatch.setattr(mod, "remove_worktree", real_remove)


# --- --include-keep: guarded per-worktree removal of KEEP rows ------------------------------

KEEP_ARGV = ["--no-gh", "--apply", "--include-keep"]


def _keep_run(repo: Path, monkeypatch, replies: list[str], *extra: str, lookup=None) -> tuple:
    monkeypatch.chdir(repo)
    asked = _answers(monkeypatch, replies)
    code = mod.main(["--repo", str(repo), *KEEP_ARGV, *extra], pr_lookup=lookup)
    return code, asked


def test_keep_dirty_needs_the_branch_name_typed_and_is_forced(
    repo: Path, tmp_path: Path, monkeypatch
) -> None:
    wrong = add_worktree(repo, tmp_path, "aaa-wrong")
    (wrong / "wip.txt").write_text("x")
    right = add_worktree(repo, tmp_path, "bbb-right")
    (right / "wip.txt").write_text("x")
    code, asked = _keep_run(repo, monkeypatch, ["y", "bbb-right"], "--yes")
    assert code == 0
    assert len(asked) == 2 and "Type 'aaa-wrong'" in asked[0]  # a plain y is not enough
    assert wrong.exists() and not right.exists()


def test_keep_unpushed_commits_survive_on_the_local_branch(
    repo: Path, tmp_path: Path, monkeypatch
) -> None:
    wt = add_worktree(repo, tmp_path, "local-only")
    sha = commit(wt, "l.txt")
    code, asked = _keep_run(repo, monkeypatch, ["y"], "--delete-branches")
    assert code == 0 and not wt.exists()
    assert asked == ["Remove this worktree? [y/N/q] "]  # clean tree: plain y/N, no force
    # `branch -d` refuses an unmerged branch, so the commit is still reachable
    assert git(repo, "rev-parse", "local-only") == sha


def test_keep_detached_unpushed_requires_typed_directory_name(
    repo: Path, tmp_path: Path, monkeypatch
) -> None:
    wt = tmp_path / "wt" / "detached-dir"
    git(repo, "worktree", "add", "-q", "--detach", str(wt), "main")
    commit(wt, "d.txt")
    code, asked = _keep_run(repo, monkeypatch, ["detached-dir"])
    assert code == 0 and "Type 'detached-dir'" in asked[0] and not wt.exists()


def test_keep_open_pr_is_asked_and_removed_on_yes(repo: Path, tmp_path: Path, monkeypatch) -> None:
    wt = _pushed_no_pr(repo, tmp_path, "feat")
    prs = {"feat": [PR(9, "OPEN", "x")]}
    code, asked = _keep_run(repo, monkeypatch, ["y"], lookup=lambda b: prs.get(b, []))
    assert code == 0 and len(asked) == 1 and not wt.exists()


def test_keep_never_offers_main_current_or_locked(repo: Path, tmp_path: Path, monkeypatch) -> None:
    locked = add_worktree(repo, tmp_path, "locked")
    git(repo, "worktree", "lock", str(locked))
    mine = add_worktree(repo, tmp_path, "mine")
    commit(mine, "m.txt")
    monkeypatch.chdir(mine)
    asked = _answers(monkeypatch, [])
    assert mod.main(["--repo", str(mine), *KEEP_ARGV]) == 0
    assert asked == []
    assert locked.exists() and mine.exists() and repo.exists()


def test_keep_quit_and_blank_leave_everything(repo: Path, tmp_path: Path, monkeypatch) -> None:
    a = add_worktree(repo, tmp_path, "aaa")
    commit(a, "a.txt")
    b = add_worktree(repo, tmp_path, "bbb")
    commit(b, "b.txt")
    code, asked = _keep_run(repo, monkeypatch, ["", "q"])
    assert code == 0 and len(asked) == 2 and a.exists() and b.exists()


def test_include_keep_needs_apply_and_a_terminal(repo: Path, tmp_path: Path, monkeypatch) -> None:
    wt = add_worktree(repo, tmp_path, "feat")
    commit(wt, "f.txt")
    monkeypatch.chdir(repo)
    assert mod.main(["--repo", str(repo), "--no-gh", "--include-keep"]) == 2
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    assert mod.main(["--repo", str(repo), *KEEP_ARGV, "--yes"]) == 2
    assert wt.exists()


def test_without_include_keep_keep_rows_are_never_asked(
    repo: Path, tmp_path: Path, monkeypatch
) -> None:
    wt = add_worktree(repo, tmp_path, "feat")
    commit(wt, "f.txt")
    monkeypatch.chdir(repo)
    asked = _answers(monkeypatch, [])
    assert mod.main(["--repo", str(repo), "--no-gh", "--apply", "--review"]) == 0
    assert asked == [] and wt.exists()


@pytest.mark.parametrize("exc", [EOFError, KeyboardInterrupt])
def test_closed_stdin_or_ctrl_c_stops_without_removing(
    repo: Path, tmp_path: Path, monkeypatch, exc: type[BaseException]
) -> None:
    wt = add_worktree(repo, tmp_path, "feat")
    commit(wt, "f.txt")
    monkeypatch.chdir(repo)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)

    def boom(_prompt: str = "") -> str:
        raise exc

    monkeypatch.setattr("builtins.input", boom)
    assert mod.main(["--repo", str(repo), *KEEP_ARGV]) == 0
    assert wt.exists()
