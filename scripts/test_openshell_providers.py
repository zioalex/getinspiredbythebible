#!/usr/bin/env python3
"""OpenShell inference provider profiles (BITB-508).

The sandbox refuses every host that no attached provider profile opens, so each inference profile
must name the hosts its client really calls, and only the OpenCode binary may use them.
"""

from __future__ import annotations

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

PROVIDERS = Path(__file__).resolve().parent.parent / "k8s/openshell/providers"
OPENCODE_BINARY = "/usr/local/bin/opencode"


def load(name: str) -> dict:
    return yaml.safe_load((PROVIDERS / f"{name}.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", ["openrouter", "opencode", "github-copilot"])
def test_inference_profile_shape(name: str) -> None:
    profile = load(name)
    assert profile["id"] == name
    assert profile["category"] == "inference"
    assert profile["inference_capable"] is True
    assert OPENCODE_BINARY in profile["binaries"]
    for endpoint in profile["endpoints"]:
        assert endpoint["port"] == 443
        assert endpoint["enforcement"] == "enforce"


def test_opencode_opens_api_and_catalogue_hosts() -> None:
    # models.opencode.ai was DENIED (policy_dns_ineligible) in the sandbox before this profile.
    hosts = {e["host"] for e in load("opencode")["endpoints"]}
    assert {"opencode.ai", "models.opencode.ai"} <= hosts
    catalogue = next(e for e in load("opencode")["endpoints"] if e["host"] == "models.opencode.ai")
    assert catalogue["access"] == "read-only"


def test_copilot_opens_every_plan_host_and_one_github_path() -> None:
    endpoints = load("github-copilot")["endpoints"]
    hosts = {e["host"] for e in endpoints}
    assert {
        "api.githubcopilot.com",
        "api.individual.githubcopilot.com",
        "api.business.githubcopilot.com",
        "api.enterprise.githubcopilot.com",
    } <= hosts
    github = [e for e in endpoints if e["host"] == "api.github.com"]
    assert len(github) == 1
    assert github[0]["rules"] == [{"allow": {"method": "GET", "path": "/copilot_internal/**"}}]


def test_copilot_does_not_share_the_github_provider_token_variable() -> None:
    copilot = load("github-copilot")["credentials"][0]["env_vars"]
    github = load("github")["credentials"][0]["env_vars"]
    assert not set(copilot) & set(github)


def test_copilot_credential_uses_the_variable_opencode_reads() -> None:
    # OpenCode 2 reads COPILOT_GITHUB_TOKEN; GITHUB_COPILOT_TOKEN (the first version) is ignored.
    credential = load("github-copilot")["credentials"][0]
    assert credential["env_vars"] == ["COPILOT_GITHUB_TOKEN"]
    assert "OAuth" in credential["description"]
