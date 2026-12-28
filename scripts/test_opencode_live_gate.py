"""The live-config gate's own logic (BITB-280, BITB-491, BITB-427)."""

import importlib.util
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("test-opencode-config-live.py")
spec = importlib.util.spec_from_file_location("live_gate", SCRIPT)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


@pytest.mark.parametrize(
    "path,strict",
    [
        (f"file://{gate.REPO_ROOT}/.opencode/plugin/task-reliability.ts", True),
        (f"file://{gate.REPO_ROOT}/.opencode/lib/helper.ts", False),
        ("file:///elsewhere/.opencode/plugin/task-reliability.ts", False),
        ("some-npm-plugin@1.0.0", False),
    ],
)
def test_repo_plugins_are_strict_without_being_listed(monkeypatch, path, strict):
    monkeypatch.setattr(gate, "parse_load_failures", lambda _: [(path, "boom")])
    failures, warnings = gate.classify_load_failures("", [])
    assert (len(failures), len(warnings)) == ((1, 0) if strict else (0, 1))


def fake_opencode(tmp_path, body):
    """A stand-in `opencode`: `body` runs with $LOG as the boot log."""
    binary = tmp_path / "opencode"
    binary.write_text(
        '#!/bin/sh\nLOG="$XDG_DATA_HOME/opencode/log/opencode.log"\n'
        'mkdir -p "$(dirname "$LOG")"\n' + body
    )
    binary.chmod(0o755)
    return str(binary)


def scratch_env(tmp_path):
    return gate.scratch_env(tmp_path / "scratch", with_keys=False)


@pytest.mark.parametrize("with_keys", [True, False])
def test_the_scratch_boot_skips_the_npm_audit(tmp_path, with_keys):
    """BITB-427: the audit keeps a cold boot busy for minutes."""
    assert (
        gate.scratch_env(tmp_path, with_keys=with_keys)["npm_config_audit"] == "false"
    )


def test_a_boot_that_reaches_init_is_not_retried(tmp_path, capsys):
    binary = fake_opencode(
        tmp_path, 'echo boot >>"$HOME.count"; echo message=init >>"$LOG"; sleep 30\n'
    )
    env = scratch_env(tmp_path)
    (tmp_path / "scratch").mkdir()
    assert "message=init" in gate.boot_with_retry(binary, env, "x", 10, "load-check")
    assert Path(env["HOME"] + ".count").read_text() == "boot\n"
    assert "load-check: scratch opencode reached init in" in capsys.readouterr().out
    assert gate.CURRENT_BOOT == {}


def test_both_failed_boots_say_where_they_stopped(tmp_path, capsys):
    binary = fake_opencode(tmp_path, 'seq -f "line %g" 1 30 >"$LOG"\n')
    gate.boot_with_retry(binary, scratch_env(tmp_path), "x", 10, "self-test")
    out = capsys.readouterr().out
    assert "boot 1 of 2" in out and "boot 2 of 2" in out
    assert "phase=self-test elapsed=" in out
    assert "| line 30" in out and "| line 11" in out and "| line 10\n" not in out


@pytest.mark.parametrize("signum", [signal.SIGTERM, signal.SIGINT])
def test_a_killed_gate_reports_its_phase_and_stops_opencode(tmp_path, signum):
    binary = fake_opencode(
        tmp_path, 'echo $$ >"$HOME.pid"; echo "last words" >"$LOG"; exec sleep 60\n'
    )
    (tmp_path / "scratch").mkdir()
    driver = (
        "import importlib.util, pathlib, signal\n"
        f"spec = importlib.util.spec_from_file_location('g', {str(SCRIPT)!r})\n"
        "g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)\n"
        f"g.resolve_binary = lambda: {binary!r}\n"
        f"env = g.scratch_env(pathlib.Path({str(tmp_path / 'scratch')!r}), with_keys=False)\n"
        "g.normal_mode = lambda b, a: g.boot_with_retry(b, env, 'x', 50, 'load-check')\n"
        "import sys; sys.argv = ['g']; g.main()\n"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", driver], stdout=subprocess.PIPE, text=True
    )
    log_file = tmp_path / "scratch/xdg/data/opencode/log/opencode.log"
    deadline = time.time() + 20
    while time.time() < deadline and not (log_file.exists() and log_file.read_text()):
        time.sleep(0.05)
    child = int((tmp_path / "scratch/home.pid").read_text())
    proc.send_signal(signum)
    out, _ = proc.communicate(timeout=20)
    assert proc.returncode == 128 + signum
    assert f"GATE KILLED by {signum.name}: phase=load-check elapsed=" in out
    assert "| last words" in out
    for _ in range(100):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            break
        if (
            Path(f"/proc/{child}/stat").exists()
            and ") Z" in Path(f"/proc/{child}/stat").read_text()
        ):
            break
        time.sleep(0.05)
    else:
        pytest.fail("the scratch opencode outlived the gate")
