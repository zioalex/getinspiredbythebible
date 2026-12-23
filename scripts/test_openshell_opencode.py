"""BITB-466: k8s/openshell/opencode.sh, run against stub `openshell` and `kubectl` commands."""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "k8s" / "openshell" / "opencode.sh"


def run(tmp_path, *args, exists):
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
        '  "gateway list") echo k8s ;;\n'
        f'  "sandbox get") exit {0 if exists else 1} ;;\n'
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
    assert calls[-1] == "sandbox exec --name dev -- opencode --standalone"


def test_runs_the_given_command(tmp_path):
    assert run(tmp_path, "gh", "--version", exists=True)[-1].endswith("-- gh --version")


def test_rm_deletes_and_creates_nothing(tmp_path):
    calls = run(tmp_path, "rm", exists=False)
    assert calls[-1] == "sandbox delete dev"
    assert not any(c.startswith(("sandbox create", "sandbox exec")) for c in calls)
