"""Regression guards for workflow triggers/concurrency (BITB-358). Offline, PyYAML only.

pr-kind.yml labels every PR seconds after it opens, so a workflow that re-runs on `labeled` and
shares a cancel-in-progress group with its `opened` run cancels one of the twins, and branch
protection can read the CANCELLED run as latest (merge BLOCKED).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
NOISY = {"labeled", "unlabeled", "edited"}

# Workflows allowed to keep a non-main push trigger alongside pull_request.
# test_update.yml: `feature/initial-implementation` push trigger, out of scope for BITB-358.
PUSH_BRANCH_ALLOWLIST = {"test_update.yml"}


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text()) or {}


def _triggers(doc: dict) -> dict:
    # PyYAML (YAML 1.1) parses an unquoted `on` key as boolean True.
    on = doc.get("on", doc.get(True))
    if isinstance(on, str):
        return {on: None}
    if isinstance(on, list):
        return {k: None for k in on}
    return on or {}


def _pr_types(doc: dict) -> set[str]:
    pr = _triggers(doc).get("pull_request") or {}
    return set(pr.get("types") or [])


def _concurrencies(doc: dict) -> list[dict]:
    found = []
    if isinstance(doc.get("concurrency"), dict):
        found.append(doc["concurrency"])
    for job in (doc.get("jobs") or {}).values():
        if isinstance(job, dict) and isinstance(job.get("concurrency"), dict):
            found.append(job["concurrency"])
    return found


def _ids(paths):
    return [p.name for p in paths]


@pytest.mark.parametrize("path", WORKFLOWS, ids=_ids(WORKFLOWS))
def test_label_runs_do_not_share_cancel_group(path: Path) -> None:
    doc = _load(path)
    if not (_pr_types(doc) & NOISY):
        pytest.skip("no labeled/unlabeled/edited trigger")
    for conc in _concurrencies(doc):
        if conc.get("cancel-in-progress") is not True:
            continue
        group = str(conc.get("group", ""))
        assert "github.run_id" in group and "github.event.action" in group, (
            f"{path.name}: cancel-in-progress group {group!r} is shared by label/edit runs and "
            "code runs; key it on github.run_id for labeled/unlabeled/edited (BITB-358)"
        )
        for action in _pr_types(doc) & NOISY:
            assert f'"{action}"' in group, f"{path.name}: group does not cover {action}"


@pytest.mark.parametrize("name", ["backlog.yml", "release-gate.yml"])
def test_fixed_workflows_use_per_run_group_for_label_events(name: str) -> None:
    group = str(_load(ROOT / ".github" / "workflows" / name)["concurrency"]["group"])
    assert "github.run_id" in group
    assert "'code'" in group  # code events (opened/synchronize/reopened/push) share one group


def test_backlog_still_listens_for_label_events() -> None:
    # The backlog-stub-edit exemption label is read from the PR, so label changes must re-run it.
    types = _pr_types(_load(ROOT / ".github" / "workflows" / "backlog.yml"))
    assert {"labeled", "unlabeled"} <= types


@pytest.mark.parametrize("path", WORKFLOWS, ids=_ids(WORKFLOWS))
def test_push_plus_pull_request_workflows_push_main_only(path: Path) -> None:
    triggers = _triggers(_load(path))
    if "push" not in triggers or "pull_request" not in triggers:
        pytest.skip("not both push and pull_request")
    if path.name in PUSH_BRANCH_ALLOWLIST:
        pytest.skip("allowlisted (see PUSH_BRANCH_ALLOWLIST)")
    push = triggers["push"] or {}
    assert push.get("branches") == ["main"], (
        f"{path.name}: push+pull_request workflow must push on main only, got "
        f"{push.get('branches')!r} (duplicate runs per PR commit, BITB-358)"
    )


def test_release_gate_skips_merged_release_prs() -> None:
    # BITB-421: the `autorelease: tagged` label lands after the merge; a gate run then would
    # evaluate the next milestone (the shipped one is closed) and overwrite the PR description.
    doc = _load(ROOT / ".github" / "workflows" / "release-gate.yml")
    condition = " ".join(str(doc["jobs"]["gate"]["if"]).split())
    assert "github.event.pull_request.merged != true" in condition
    assert "release-please--" in condition
