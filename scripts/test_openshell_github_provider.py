"""BITB-467: the sandbox's GitHub token may push to the bot's fork only."""

from pathlib import Path

import yaml

PROFILE = Path(__file__).resolve().parents[1] / "k8s" / "openshell" / "providers" / "github.yaml"
FORK = "vq-devbot0/getinspiredbythebible"
UPSTREAM = "zioalex/getinspiredbythebible"


def writes():
    found = set()
    for endpoint in yaml.safe_load(PROFILE.read_text())["endpoints"]:
        for rule in endpoint.get("rules", []):
            allow = rule["allow"]
            if allow["method"] not in {"GET", "HEAD", "OPTIONS"}:
                found.add((endpoint["host"], allow["method"], allow["path"]))
        # OpenShell's default is `audit`, which only logs a violation.
        assert endpoint["enforcement"] == "enforce"
        # An endpoint without explicit rules must be a read-only preset.
        assert endpoint.get("rules") or endpoint["access"] == "read-only"
    return found


def test_the_only_writes_are_push_to_the_fork_fork_sync_and_pull_requests():
    assert writes() == {
        ("api.github.com", "POST", f"/repos/{UPSTREAM}/pulls"),
        ("api.github.com", "PATCH", f"/repos/{UPSTREAM}/pulls/*"),
        ("api.github.com", "POST", f"/repos/{FORK}/merge-upstream"),
        ("github.com", "POST", "/**/git-upload-pack"),
        ("github.com", "POST", f"/{FORK}.git/git-receive-pack"),
        ("github.com", "POST", f"/{FORK}/git-receive-pack"),
    }
