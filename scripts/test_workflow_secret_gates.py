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
