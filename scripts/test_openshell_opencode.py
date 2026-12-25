"""BITB-466: k8s/openshell/opencode.sh, run against stub `openshell` and `kubectl` commands."""

import os
import shlex
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "k8s" / "openshell" / "opencode.sh"


FORK_PUSH = "path: /vq-devbot0/getinspiredbythebible.git/git-receive-pack"
UPSTREAM_PUSH = "path: /zioalex/getinspiredbythebible.git/git-receive-pack"


def run(tmp_path, *args, exists, cloned=True, profile=None, attached=False):
    home = tmp_path / "home"
    mtls = home / ".config/openshell/gateways/k8s/mtls"
    mtls.mkdir(parents=True)
    for name in ("ca.crt", "tls.crt", "tls.key"):
        (mtls / name).write_text("x")
    bin_dir = home / ".local/bin"
    bin_dir.mkdir(parents=True)
    log = tmp_path / "calls"
    (bin_dir / "openshell").write_text(
        f'#!/bin/sh\necho "$@" >>"{log}"\n'
        'case "$1 $2" in\n'
        f'  "provider get") exit {1 if profile is None else 0} ;;\n'
        f'  "provider profile") printf "%s\\n" {" ".join(map(shlex.quote, profile or []))} ;;\n'
        f'  "sandbox provider") if [ "$3" = list ]; then echo {"github" if attached else "openrouter"}; fi ;;\n'
        '  "gateway list") echo k8s ;;\n'
        f'  "sandbox get") exit {0 if exists else 1} ;;\n'
        f'  "sandbox exec") case "$*" in *"test -d"*) exit {0 if cloned else 1} ;; esac ;;\n'
        "esac\n"
    )
    (bin_dir / "kubectl").write_text("#!/bin/sh\nexit 0\n")
    for stub in bin_dir.iterdir():
        stub.chmod(0o755)
    env = {"HOME": str(home), "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    subprocess.run(["bash", str(SCRIPT), *args], env=env, check=True, timeout=60)
    return log.read_text().splitlines()


@pytest.mark.parametrize("exists", [True, False])
def test_creates_the_sandbox_only_when_missing_then_starts_opencode(tmp_path, exists):
    calls = run(tmp_path, exists=exists)
    created = [c for c in calls if c.startswith("sandbox create")]
    assert len(created) == (0 if exists else 1)
    if created:
        assert "--provider openrouter" in created[0]
    assert calls[-1] == (
        "sandbox exec --name dev --workdir /sandbox/getinspiredbythebible -- opencode --standalone"
    )


def test_runs_the_given_command(tmp_path):
    assert run(tmp_path, "gh", "--version", exists=True)[-1].endswith("-- gh --version")


def test_rm_deletes_and_creates_nothing(tmp_path):
    calls = run(tmp_path, "rm", exists=False)
    assert calls[-1] == "sandbox delete dev"
    assert not any(c.startswith(("sandbox create", "sandbox exec")) for c in calls)


@pytest.mark.parametrize("cloned", [True, False])
def test_clones_read_only_only_when_the_repo_is_missing(tmp_path, cloned):
    calls = run(tmp_path, exists=True, cloned=cloned)
    updates = [c for c in calls if c.startswith("policy update")]
    assert len(updates) == (0 if cloned else 2)
    assert any("git clone" in c for c in calls) is not cloned
    assert not any("receive-pack" in c for c in calls)
    if not cloned:
        assert "--add-endpoint github.com:443:read-only:rest:enforce" in updates[0]
        post = "github.com:443:POST:/zioalex/getinspiredbythebible.git/git-upload-pack"
        assert updates[1].endswith(f"--add-allow {post}")


def attaches(calls):
    return [c for c in calls if c.startswith("sandbox provider attach")]


def test_without_a_github_provider_nothing_is_attached(tmp_path):
    calls = run(tmp_path, exists=True)
    assert not attaches(calls)
    assert not any("setup-git" in c for c in calls)


@pytest.mark.parametrize("attached", [True, False])
def test_attaches_the_bot_provider_and_adds_the_fork_remote(tmp_path, attached):
    calls = run(tmp_path, exists=True, profile=[FORK_PUSH], attached=attached)
    assert attaches(calls) == ([] if attached else ["sandbox provider attach dev github --wait"])
    setup = next(c for c in calls if "setup-git" in c)
    assert "https://github.com/vq-devbot0/getinspiredbythebible.git" in setup
    assert "remote.pushDefault fork" in setup


@pytest.mark.parametrize("profile", [[UPSTREAM_PUSH], [FORK_PUSH, UPSTREAM_PUSH], []])
def test_refuses_a_profile_that_can_push_anywhere_else(tmp_path, profile):
    calls = run(tmp_path, exists=True, profile=profile)
    assert not attaches(calls)
    assert not any("setup-git" in c for c in calls)
