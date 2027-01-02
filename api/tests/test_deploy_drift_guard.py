"""BITB-067 / BITB-576: the deployed-vs-main drift check (real git, fake `az`)."""

import importlib.util
import os
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _REPO_ROOT / "scripts" / "monitor" / "check_deploy_drift.py"
_WORKFLOW = _REPO_ROOT / ".github" / "workflows" / "prod-deploy-drift.yml"
_REAL_RUN = subprocess.run


def _load_script():
    spec = importlib.util.spec_from_file_location("check_deploy_drift", _SCRIPT)
    assert spec and spec.loader, f"cannot load {_SCRIPT}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load_script()
_WORKFLOW_YAML = yaml.safe_load(_WORKFLOW.read_text())


class _Repo:
    """A throwaway git repository with controlled commit dates."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir()
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str, when: int | None = None) -> str:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_AUTHOR_NAME="Test",
            GIT_AUTHOR_EMAIL="test@example.invalid",
            GIT_COMMITTER_NAME="Test",
            GIT_COMMITTER_EMAIL="test@example.invalid",
        )
        if when is not None:
            env.update(GIT_AUTHOR_DATE=f"{when} +0000", GIT_COMMITTER_DATE=f"{when} +0000")
        result = _REAL_RUN(
            ["git", "-C", str(self.path), "-c", "commit.gpgsign=false", *args],
            check=True,
            capture_output=True,
            text=True,
            env=env,
        )
        return result.stdout.strip()

    def commit(self, file: str, age_min: int = 120) -> str:
        target = self.path / file
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as fh:
            fh.write("change\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", file, when=int(time.time()) - age_min * 60)
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path) -> _Repo:
    return _Repo(tmp_path / "repo")


def _fake_az(images: dict[str, str | None]):
    """Fake only `az`; every other command (git) runs for real."""

    def run(cmd, **kwargs):
        if cmd[0] != "az":
            return _REAL_RUN(cmd, **kwargs)
        assert cmd[:3] == ["az", "containerapp", "show"]
        assert cmd[cmd.index("--resource-group") + 1] == "rg"
        assert cmd[cmd.index("--query") + 1] == "properties.template.containers[0].image"
        image = images[cmd[cmd.index("--name") + 1]]
        if image is None:
            return subprocess.CompletedProcess(cmd, 1, "", "boom")
        return subprocess.CompletedProcess(cmd, 0, image + "\n", "")

    return run


def _image(tag: str) -> str:
    return f"registry.example.invalid/app:{tag}"


def _run(monkeypatch, tmp_path, repo, backend, frontend, threshold="45", rg="rg"):
    """`backend` / `frontend` are full image references, or None for an `az` failure."""
    monkeypatch.setattr(guard.subprocess, "run", _fake_az({"be": backend, "fe": frontend}))
    detail = tmp_path / "detail.txt"
    argv = ["--repo", str(repo.path), "--detail-out", str(detail), "--resource-group", rg]
    argv += ["--backend-app", "be", "--frontend-app", "fe", "--threshold-minutes", threshold]
    code = guard.main(argv)
    return code, (detail.read_text() if detail.exists() else "")


def _base(repo: _Repo) -> tuple[str, str]:
    """One backend and one frontend commit; returns (expected backend, expected frontend)."""
    return repo.commit("api/a.py", age_min=180), repo.commit("frontend/a.ts", age_min=170)


# --- containment ---------------------------------------------------------------------------


def test_exact_match(monkeypatch, tmp_path, repo, capsys) -> None:
    api, web = _base(repo)
    code, detail = _run(monkeypatch, tmp_path, repo, _image(api), _image(web))
    assert code == 0 and detail == ""
    out = capsys.readouterr().out
    assert "OK: backend" in out and "OK: frontend" in out


def test_later_commit_touching_something_else_is_not_drift(monkeypatch, tmp_path, repo) -> None:
    """BITB-576 regression: the deployed commit contains the expected ones."""
    _base(repo)
    head = repo.commit("deployment/main.tf")
    code, detail = _run(monkeypatch, tmp_path, repo, _image(head), _image(head))
    assert code == 0 and detail == ""


def test_short_sha_tag(monkeypatch, tmp_path, repo) -> None:
    _base(repo)
    head = repo.commit("ios/a.swift")
    code, _ = _run(monkeypatch, tmp_path, repo, _image(head[:7]), _image(head[:12]))
    assert code == 0


# --- drift ---------------------------------------------------------------------------------


def test_deployed_older_commit_is_drift(monkeypatch, tmp_path, repo) -> None:
    old_api, web = _base(repo)
    new_api = repo.commit("api/b.py", age_min=100)
    code, detail = _run(monkeypatch, tmp_path, repo, _image(old_api), _image(web))
    assert code == 1
    assert f"backend drift: main expects {new_api[:12]} (100m old)" in detail


def test_diverged_branch_is_drift(monkeypatch, tmp_path, repo) -> None:
    _base(repo)
    repo.git("checkout", "-q", "-b", "side")
    side = repo.commit("docs/side.md")
    repo.git("checkout", "-q", "main")
    repo.commit("api/b.py", age_min=100)
    repo.commit("frontend/b.ts", age_min=100)
    code, detail = _run(monkeypatch, tmp_path, repo, _image(side), _image(side))
    assert code == 1
    assert "backend drift" in detail and "frontend drift" in detail


def test_branch_that_reverts_the_expected_commit_is_drift(monkeypatch, tmp_path, repo) -> None:
    """The branch has the expected commit in its history, but not its change."""
    api, web = _base(repo)
    repo.git("checkout", "-q", "-b", "side")
    repo.git("revert", "--no-edit", api)
    side = repo.git("rev-parse", "HEAD")
    repo.git("checkout", "-q", "main")
    code, detail = _run(monkeypatch, tmp_path, repo, _image(side), _image(web))
    assert code == 1 and "backend drift" in detail and "frontend drift" not in detail


def test_unknown_sha_is_drift(monkeypatch, tmp_path, repo) -> None:
    _, web = _base(repo)
    code, detail = _run(monkeypatch, tmp_path, repo, _image("0" * 40), _image(web))
    assert code == 1 and "production is running 000000000000" in detail


@pytest.mark.parametrize("name", ["v1.65.0", "latest"])
def test_non_sha_tag_is_drift_even_if_git_resolves_it(monkeypatch, tmp_path, repo, name) -> None:
    _, web = _base(repo)
    repo.git("tag", name)
    code, detail = _run(monkeypatch, tmp_path, repo, _image(name), _image(web))
    assert code == 1 and f"production is running {name}" in detail


def test_image_without_tag_is_drift(monkeypatch, tmp_path, repo) -> None:
    _, web = _base(repo)
    code, detail = _run(monkeypatch, tmp_path, repo, "registry.example.invalid/app", _image(web))
    assert code == 1 and "backend drift" in detail and "frontend drift" not in detail


def test_only_one_component_drifting(monkeypatch, tmp_path, repo) -> None:
    api, old_web = _base(repo)
    repo.commit("frontend/b.ts", age_min=100)
    code, detail = _run(monkeypatch, tmp_path, repo, _image(api), _image(old_web))
    assert code == 1 and "frontend drift" in detail and "backend drift" not in detail


def test_detail_file_and_stdout(monkeypatch, tmp_path, repo, capsys) -> None:
    old_api, web = _base(repo)
    new_api = repo.commit("api/b.py", age_min=90)
    code, detail = _run(monkeypatch, tmp_path, repo, _image(old_api), _image(web))
    assert code == 1
    assert detail == (
        f"backend drift: main expects {new_api[:12]} (90m old), "
        f"production is running {old_api[:12]}\n"
        "\n"
        "A merged prod-affecting change has not reached production.\n"
        "Check for an azure-deploy run parked in the 'production' approval gate,\n"
        "or a deploy of a branch that is not main.\n"
    )
    assert detail in capsys.readouterr().out


# --- grace period and skips ----------------------------------------------------------------


def test_young_expected_commit_is_not_drift(monkeypatch, tmp_path, repo, capsys) -> None:
    old_api, web = _base(repo)
    repo.commit("api/b.py", age_min=5)
    code, detail = _run(monkeypatch, tmp_path, repo, _image(old_api), _image(web))
    assert code == 0 and detail == ""
    assert "deploy likely in flight, not drift" in capsys.readouterr().out


@pytest.mark.parametrize("age,state", [(44, "in-flight"), (45, "drift")])
def test_threshold_boundary(age, state) -> None:
    assert guard.evaluate("backend", "a" * 40, "b" * 40, False, age, 45)[0] == state


def test_az_failure_warns_and_passes(monkeypatch, tmp_path, repo, capsys) -> None:
    _base(repo)
    code, detail = _run(monkeypatch, tmp_path, repo, None, None)
    assert code == 0 and detail == ""
    out = capsys.readouterr().out
    assert "::warning::could not resolve deployed image for be; skipping backend" in out
    assert "::warning::could not resolve deployed image for fe; skipping frontend" in out


def test_az_failure_does_not_hide_other_drift(monkeypatch, tmp_path, repo) -> None:
    _base(repo)
    code, detail = _run(monkeypatch, tmp_path, repo, None, _image("0" * 40))
    assert code == 1 and "frontend drift" in detail


def test_no_history_for_path_warns_and_passes(monkeypatch, tmp_path, repo, capsys) -> None:
    api = repo.commit("api/a.py")
    code, _ = _run(monkeypatch, tmp_path, repo, _image(api), _image(api))
    assert code == 0
    assert "::warning::no commit history for frontend/" in capsys.readouterr().out


# --- configuration -------------------------------------------------------------------------


@pytest.mark.parametrize("threshold", ["", "abc", "-5", "4.5"])
def test_bad_threshold(monkeypatch, tmp_path, repo, threshold) -> None:
    code, detail = _run(monkeypatch, tmp_path, repo, None, None, threshold=threshold)
    assert code == 1 and "threshold missing or not a whole number" in detail


def test_missing_resource_group(monkeypatch, tmp_path, repo) -> None:
    code, detail = _run(monkeypatch, tmp_path, repo, None, None, rg="")
    assert code == 1 and "no resource group" in detail


@pytest.mark.parametrize(
    ("missing", "message"),
    [("BACKEND_APP_NAME", "no backend app"), ("FRONTEND_APP_NAME", "no frontend app")],
)
def test_config_from_env(monkeypatch, tmp_path, missing, message) -> None:
    env = {
        "RESOURCE_GROUP": "rg",
        "BACKEND_APP_NAME": "be",
        "FRONTEND_APP_NAME": "fe",
        "DRIFT_THRESHOLD_MINUTES": "45",
    }
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv(missing)
    detail = tmp_path / "detail.txt"
    assert guard.main(["--detail-out", str(detail)]) == 1
    assert message in detail.read_text()


def test_not_a_git_repository_fails(monkeypatch, tmp_path) -> None:
    (tmp_path / "plain").mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    plain = SimpleNamespace(path=tmp_path / "plain")
    code, detail = _run(monkeypatch, tmp_path, plain, _image("a" * 40), _image("a" * 40))
    assert code == 1 and "could not check deploy drift" in detail


# --- workflow ------------------------------------------------------------------------------


def test_workflow_job_runs_script_with_full_history() -> None:
    steps = _WORKFLOW_YAML["jobs"]["deploy-drift"]["steps"]
    assert steps[0]["uses"].startswith("actions/checkout@")
    assert steps[0]["with"]["fetch-depth"] == 0
    check = next(s for s in steps if s.get("id") == "drift")
    assert check["run"].strip() == (
        "python3 scripts/monitor/check_deploy_drift.py " '--detail-out "$RUNNER_TEMP/detail.txt"'
    )
    last = steps[-1]
    assert last["uses"] == "./.github/actions/notify-telegram"
    assert last["if"] == "always()"
    assert last["with"]["job_name"] == "deploy-drift"


def test_workflow_env_provides_script_config() -> None:
    env = _WORKFLOW_YAML["env"]
    for name in ("RESOURCE_GROUP", "BACKEND_APP_NAME", "FRONTEND_APP_NAME"):
        assert env[name]
    assert str(env["DRIFT_THRESHOLD_MINUTES"]).isdigit()
