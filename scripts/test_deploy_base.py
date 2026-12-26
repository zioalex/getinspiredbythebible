"""Tests for scripts/deploy_base.py (BITB-465)."""

import subprocess
from pathlib import Path

import deploy_base

A, B, C = "a" * 40, "b" * 40, "c" * 40


def _run(sha, conclusion="success", title=None):
    return {"display_title": title or f"Deploy main @{sha}", "conclusion": conclusion}


def test_picks_the_newest_successful_run():
    assert deploy_base.last_deployed_sha([_run(B), _run(A)], lambda _: True) == B


def test_a_rerun_of_an_older_deploy_is_the_latest_one():
    older = {**_run(A), "run_started_at": "2026-12-22T12:00:00Z"}
    newer = {**_run(B), "run_started_at": "2026-12-22T11:00:00Z"}
    assert deploy_base.last_deployed_sha([newer, older], lambda _: True) == A


def test_skips_cancelled_failed_and_skipped_runs():
    runs = [_run(C, "cancelled"), _run(B, "failure"), _run(B, "skipped"), _run(A)]
    assert deploy_base.last_deployed_sha(runs, lambda _: True) == A


def test_ignores_old_run_names_and_manual_runs():
    runs = [_run(C, title=f"Deploy main ({C})"), _run(B, title="Manual deploy (main)")]
    assert deploy_base.last_deployed_sha(runs, lambda _: True) is None


def test_skips_a_commit_that_is_not_in_history():
    assert deploy_base.last_deployed_sha([_run(C), _run(A)], lambda sha: sha != C) == A


def test_nothing_when_there_are_no_runs():
    assert deploy_base.last_deployed_sha([], lambda _: True) is None


def test_is_ancestor_against_the_real_repository(monkeypatch):
    monkeypatch.chdir(Path(__file__).resolve().parents[1])
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    assert deploy_base.is_ancestor(head)
    assert not deploy_base.is_ancestor("0" * 40)
