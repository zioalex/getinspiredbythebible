"""Guards the per-runner database firewall wiring in the deploy pipeline (BITB-468).

Runners that AllowAzureServices does not admit cannot reach production Postgres, so every job that
connects opens a temporary rule first and always removes it. Same approach and scope as
`test_deploy_workflow_migrations.py`: a regression guard, not a schema validation.
"""

from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[2]
_WORKFLOW_PATH = _REPO_ROOT / ".github" / "workflows" / "azure-deploy.yml"

_SCRIPT = "scripts/ci_db_firewall.sh"
_OPEN = f"bash .pyver/{_SCRIPT} open"
_CLOSE = f"bash .pyver/{_SCRIPT} close"
_DB_HOST = "${{ steps.db.outputs.db_host }}"
_DB_JOBS = {"run-migrations", "seed-database", "seed-database-post"}


def _jobs() -> dict:
    return yaml.safe_load(_WORKFLOW_PATH.read_text())["jobs"]


def _index(steps: list[dict], run: str) -> int:
    found = [i for i, step in enumerate(steps) if (step.get("run") or "").strip() == run]
    assert len(found) == 1, f"expected exactly one step running {run!r}"
    return found[0]


def _db_steps(steps: list[dict]) -> list[int]:
    return [i for i, step in enumerate(steps) if "DB_PASS" in (step.get("env") or {})]


def test_the_jobs_that_connect_are_the_known_three():
    connecting = {
        name
        for name, job in _jobs().items()
        if any((step.get("env") or {}).get("DB_HOST") == _DB_HOST for step in job.get("steps", []))
    }
    assert connecting == _DB_JOBS


def test_firewall_is_opened_before_and_closed_after_every_database_step():
    for name in _DB_JOBS:
        steps = _jobs()[name]["steps"]
        db = next(i for i, step in enumerate(steps) if step.get("id") == "db")
        opened = _index(steps, _OPEN)
        closed = _index(steps, _CLOSE)
        database_steps = _db_steps(steps)
        assert database_steps, name
        assert db < opened < min(database_steps), name
        assert max(database_steps) < closed, name
        assert closed == len(steps) - 1, name


def test_firewall_steps_are_bounded_and_close_always_runs():
    for name in _DB_JOBS:
        steps = _jobs()[name]["steps"]
        opened, closed = steps[_index(steps, _OPEN)], steps[_index(steps, _CLOSE)]
        for step in (opened, closed):
            assert step["env"]["DB_HOST"] == _DB_HOST, name
            assert step["timeout-minutes"] > 0, name
        assert not opened.get("continue-on-error"), name
        assert "if" not in opened, name
        assert closed["if"] == "always()", name
        assert closed["continue-on-error"] is True, name


def test_script_comes_from_the_workflow_commit_and_is_not_wiped():
    assert (_REPO_ROOT / _SCRIPT).is_file()
    for name in _DB_JOBS:
        steps = _jobs()[name]["steps"]
        checkouts = [
            i for i, s in enumerate(steps) if s.get("uses", "").startswith("actions/checkout@")
        ]
        scripts = [i for i in checkouts if steps[i].get("with", {}).get("path") == ".pyver"]
        assert len(scripts) == 1, name
        with_block = steps[scripts[0]]["with"]
        assert with_block["ref"] == "${{ github.sha }}", name
        assert with_block["sparse-checkout"].split() == [".python-version", _SCRIPT], name
        # A later checkout into the workspace root would delete .pyver before `close` runs.
        assert checkouts[-1] == scripts[0], name
        assert scripts[0] < _index(steps, _OPEN), name


def test_matrix_legs_use_distinct_rule_names():
    steps = _jobs()["seed-database"]["steps"]
    assert steps[_index(steps, _OPEN)]["env"]["RULE_SUFFIX"] == "${{ matrix.translation }}"
