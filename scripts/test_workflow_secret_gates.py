"""BITB-466: a pushed branch, PR or tag must not reach production credentials without approval."""

from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
ARM = ["ARM_CLIENT_ID", "ARM_CLIENT_SECRET", "ARM_SUBSCRIPTION_ID", "ARM_TENANT_ID"]
GATE = "${{ github.event_name == 'pull_request' && 'pr-secrets' || '' }}"


def load(name):
    return yaml.safe_load((WORKFLOWS / name).read_text())


@pytest.mark.parametrize("name", ARM)
def test_pull_requests_get_no_azure_credentials_by_default(name):
    value = load("azure-deploy.yml")["env"][name]
    assert value == f"${{{{ github.event_name != 'pull_request' && secrets.{name} || '' }}}}"


def test_pr_jobs_using_secrets_wait_for_approval():
    for job_name, job in load("azure-deploy.yml")["jobs"].items():
        condition = str(job.get("if", ""))
        never_on_pr = (
            "github.event_name != 'pull_request'" in condition
            or "github.event_name == 'workflow_dispatch' && inputs.action == 'destroy'" == condition
            or job_name in {"functional-tests", "run-migrations"}
        )
        if not never_on_pr and "secrets." in yaml.safe_dump(job):
            assert job.get("environment") == GATE, job_name


def test_every_job_using_play_or_signing_secrets_runs_in_play_store():
    names = (
        "GOOGLE_PLAY_JSON_KEY",
        "KEYSTORE_FILE",
        "KEYSTORE_PASSWORD",
        "KEY_ALIAS",
        "KEY_PASSWORD",
    )
    found = []
    for path in sorted(WORKFLOWS.glob("*.yml")):
        for job_name, job in load(path.name)["jobs"].items():
            text = yaml.safe_dump(job, width=1000)
            if any(f"secrets.{name} " in text for name in names):
                found.append(f"{path.name}:{job_name}")
                assert job.get("environment") == "play-store", found[-1]
    assert found == ["android-promote.yml:promote", "android-publish.yml:publish"]


def test_deploy_after_tests_runs_only_for_pushes_to_this_repository():
    """BITB-479: workflow_run's branch filter alone also matches other repositories' `main`."""
    jobs = load("azure-deploy.yml")["jobs"]
    condition = " ".join(jobs["changes"]["if"].split())
    assert condition == (
        "github.event_name != 'workflow_run' || "
        "(github.event.workflow_run.conclusion == 'success' && "
        "github.event.workflow_run.event == 'push' && "
        "github.event.workflow_run.head_repository.full_name == github.repository)"
    )
    for name, job in jobs.items():
        if name == "destroy":  # workflow_dispatch only
            continue
        needs = job.get("needs", [])
        assert name == "changes" or needs, name


def test_no_other_workflow_is_triggered_by_workflow_run():
    triggered = [
        path.name
        for path in sorted(WORKFLOWS.glob("*.yml"))
        if "workflow_run" in (load(path.name).get(True) or load(path.name).get("on") or {})
    ]
    assert triggered == ["azure-deploy.yml"]


def test_rejected_runs_do_not_share_the_deploy_concurrency_group():
    workflow = load("azure-deploy.yml")
    condition = " ".join(workflow["jobs"]["changes"]["if"].split())
    group = " ".join(workflow["concurrency"]["group"].split())
    assert group == (
        f"${{{{ ({condition}) && format('deploy-{{0}}', github.ref) "
        "|| format('deploy-skipped-{0}', github.run_id) }}"
    )
