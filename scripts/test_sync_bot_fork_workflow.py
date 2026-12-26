"""BITB-503: the fork-sync workflow stays narrow: main pushes only, one secret, no repository code."""

from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "sync-bot-fork.yml"


def load():
    return yaml.safe_load(WORKFLOW.read_text())


def test_runs_only_after_a_push_to_main_or_by_hand():
    doc = load()
    assert doc["on"] == {"push": {"branches": ["main"]}, "workflow_dispatch": {}}


def test_grants_the_github_token_nothing():
    assert load()["permissions"] == {}


def test_runs_only_in_this_repository():
    (job,) = load()["jobs"].values()
    assert job["if"] == "github.repository == 'zioalex/getinspiredbythebible'"


def test_checks_out_nothing_and_uses_one_secret():
    (job,) = load()["jobs"].values()
    (step,) = job["steps"]
    assert "uses" not in step
    text = WORKFLOW.read_text()
    assert text.count("secrets.") == 1
    assert step["env"] == {"GH_TOKEN": "${{ secrets.BOT_FORK_SYNC_TOKEN }}"}


def test_syncs_only_the_fork_main():
    (job,) = load()["jobs"].values()
    run = job["steps"][0]["run"]
    assert "repos/vq-devbot0/getinspiredbythebible/merge-upstream -f branch=main" in run
    assert run.count("gh api") == 1
    assert "zioalex/" not in run


def test_never_cancels_a_running_sync():
    assert load()["concurrency"] == {"group": "sync-bot-fork", "cancel-in-progress": False}
