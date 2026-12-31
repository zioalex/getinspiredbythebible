"""The live-config gate's own logic (BITB-280, BITB-427, BITB-567)."""

import importlib.util
import os
import re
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

# Copied from opencode 2.6.7 output.
PLUGIN_LIST = """\
ID                 VERSION  SOURCE
opencode-fallback  0.3.1    opencode-runtime-fallback@0.3.1
-                  local    /repo/.opencode/plugin/canary.ts
-                  -        no-such-plugin@1.0.0
"""
LOG = r"""
timestamp=T level=INFO run=1 msg="loading plugin" id=/r/a.ts entrypoint=file:///r/a.ts role=server
timestamp=T level=WARN run=1 message="failed to load plugin" target=/r/a.ts ref=err_1 cause="Cause([Fail(at [\"default\"])])" http.span=1 role=server
timestamp=T level=WARN run=1 message="failed to load plugin" target=/r/a.ts ref=err_2 cause="Cause([Fail(at [\"default\"])])" http.span=9 role=server
timestamp=T level=WARN run=1 message="failed to load plugin" plugin.id=b cause="Cause([Die(Error: boom)])" http.span=2 role=server
timestamp=T level=WARN run=1 message="configuration normalization diagnostic" source=/r/opencode.json path=$.provider.x kind=invalid action="skipped malformed recognized value" role=server
timestamp=T level=ERROR run=1 message="Failed to fetch models.dev" cause="offline" role=server
"""


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(gate, "POLL_S", 0.05)
    monkeypatch.setattr(gate, "GRACE_S", 0)


def fake_opencode(tmp_path, plugin_list=PLUGIN_LIST, serve="exec sleep 60"):
    """A stand-in `opencode`: serve, plugin list and debug agents."""
    (tmp_path / "list").write_text(plugin_list)
    binary = tmp_path / "opencode"
    binary.write_text(
        '#!/bin/sh\ncase "$1" in\n'
        '  serve) LOG="$XDG_DATA_HOME/opencode/log/opencode.log"\n'
        '    mkdir -p "$(dirname "$LOG")"; echo "last words" >"$LOG"; echo $$ >"$HOME/pid"\n'
        '    echo "server listening on http://127.0.0.1:1"\n'
        '    echo "server password hunter2"\n'
        f"    {serve} ;;\n"
        f"  plugin) cat '{tmp_path}/list' ;;\n"
        '  debug) echo \'[{"id": "build"}]\' ;;\nesac\n'
    )
    binary.chmod(0o755)
    return str(binary)


def test_the_gate_tests_the_version_of_the_sandbox_image():
    assert re.fullmatch(r"2\.\d+\.\d+", gate.sandbox_version())


@pytest.mark.parametrize("output,ok", [("opencode v{}", 1), ("{}", 1), ("1.18.31", 0)])
def test_another_opencode_version_is_refused(tmp_path, output, ok):
    binary = tmp_path / "opencode"
    binary.write_text(f"#!/bin/sh\necho '{output.format(gate.sandbox_version())}'\n")
    binary.chmod(0o755)
    if ok:
        gate.check_version(str(binary))
    else:
        with pytest.raises(gate.GateError, match="@opencode/cli@2"):
            gate.check_version(str(binary))


def test_the_scratch_sees_no_provider_key_or_user_setting(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "placeholder")
    monkeypatch.setenv("OPENCODE_CONFIG", "/elsewhere.json")
    env = gate.scratch_env(tmp_path)
    assert "OPENROUTER_API_KEY" not in env and "OPENCODE_CONFIG" not in env
    for name in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        assert env[name].startswith(str(tmp_path))


def test_plugin_list_is_read_as_source_to_id():
    assert gate.parse_plugin_list("No plugins found\n") == {}
    assert gate.parse_plugin_list(PLUGIN_LIST) == {
        "opencode-runtime-fallback@0.3.1": "opencode-fallback",
        "/repo/.opencode/plugin/canary.ts": "-",
        "no-such-plugin@1.0.0": "-",
    }


def test_expected_plugins_are_the_listed_ones_and_the_plugin_files():
    found = gate.expected_plugins(
        {"plugin": ["a@1", ["b@2", {"x": 1}], "file:///c.ts"]}
    )
    assert found == [
        "a@1",
        "b@2",
        "/c.ts",
        str(gate.PLUGIN_DIR / "task-reliability.ts"),
    ]


def test_logged_problems_are_reported_once_and_other_errors_are_not():
    problems = gate.logged_problems(LOG)
    assert [p.split(" cause=")[0].split(" action=")[0] for p in problems] == [
        "failed to load plugin: target=/r/a.ts",
        "failed to load plugin: plugin.id=b",
        "configuration normalization diagnostic: source=/r/opencode.json path=$.provider.x",
    ]


def test_missing_and_failed_plugins_and_agents_are_problems():
    loaded = {
        "plugins": gate.parse_plugin_list(PLUGIN_LIST),
        "agents": {"build"},
        "log": "",
    }
    good = ["opencode-runtime-fallback@0.3.1"]
    assert gate.find_problems(loaded, good, {"build"}) == []
    assert gate.find_problems(
        loaded, [*good, "no-such-plugin@1.0.0", "absent"], {"build", "plan"}
    ) == [
        "plugin not loaded: no-such-plugin@1.0.0",
        "plugin not loaded: absent",
        "agent missing at runtime: plan",
    ]


def test_a_boot_that_lists_every_expected_plugin_is_not_retried(tmp_path, capsys):
    scratches = []
    loaded = gate.boot_with_retry(
        fake_opencode(tmp_path), "load-check", scratches, ["no-such-plugin@1.0.0"]
    )
    assert loaded["agents"] == {"build"} and "last words" in loaded["log"]
    assert len(scratches) == 1 and gate.CURRENT_BOOT == {}
    assert "load-check: scratch opencode loaded in" in capsys.readouterr().out


def test_a_partial_plugin_list_is_not_taken_for_the_end(tmp_path, monkeypatch, capsys):
    """opencode lists local plugins seconds before npm ones."""
    monkeypatch.setattr(gate, "BOOT_TIMEOUT_S", 1)
    scratches = []
    with pytest.raises(gate.GateError, match="never finished loading"):
        gate.boot_with_retry(
            fake_opencode(tmp_path), "load-check", scratches, ["still-installing@1"]
        )
    out = capsys.readouterr().out
    assert "boot 1 of 2" in out and "boot 2 of 2" in out
    assert "phase=load-check elapsed=" in out and "| last words" in out
    assert "hunter2" not in out
    assert scratches[0] != scratches[1], "the retry must start from a fresh scratch"


def test_a_server_that_dies_is_reported_without_waiting(tmp_path):
    started = time.time()
    with pytest.raises(gate.GateError):
        gate.boot_with_retry(
            fake_opencode(tmp_path, serve="exit 3"), "load-check", [], ["never@1"]
        )
    assert time.time() - started < 20


@pytest.mark.parametrize("signum", [signal.SIGTERM, signal.SIGINT])
def test_a_killed_gate_reports_its_phase_and_stops_opencode(tmp_path, signum):
    binary = fake_opencode(tmp_path)
    driver = (
        "import importlib.util, pathlib, sys\n"
        f"spec = importlib.util.spec_from_file_location('g', {str(SCRIPT)!r})\n"
        "g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)\n"
        f"scratch = pathlib.Path({str(tmp_path / 'scratch')!r})\n"
        "g.make_scratch = lambda phase: (scratch / 'home').mkdir(parents=True) or scratch\n"
        f"g.resolve_binary = lambda: {binary!r}\n"
        "g.normal_mode = lambda b, s: g.boot_with_retry(b, 'load-check', s, ['x@1'])\n"
        "sys.argv = ['g']; g.main()\n"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", driver], stdout=subprocess.PIPE, text=True
    )
    pid_file = tmp_path / "scratch/home/pid"
    deadline = time.time() + 20
    while time.time() < deadline and not (pid_file.exists() and pid_file.read_text()):
        time.sleep(0.05)
    child = int(pid_file.read_text())
    proc.send_signal(signum)
    out, _ = proc.communicate(timeout=20)
    assert proc.returncode == 128 + signum
    assert f"GATE KILLED by {signum.name}: phase=load-check elapsed=" in out
    assert "| last words" in out
    for _ in range(100):
        stat = Path(f"/proc/{child}/stat")
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            break
        if stat.exists() and ") Z" in stat.read_text():
            break
        time.sleep(0.05)
    else:
        pytest.fail("the scratch opencode outlived the gate")
