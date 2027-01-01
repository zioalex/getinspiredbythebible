"""Tests for scripts/android_api_compat.sh with a fake adb, and for its use in CI (BITB-522)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "android_api_compat.sh"
JOB = yaml.safe_load((ROOT / ".github/workflows/android-ci.yml").read_text())["jobs"][
    "api-compatibility"
]

# Logs each call. Behaviour of the n-th install comes from INSTALLS ("ok hang refuse ...").
FAKE_ADB = r"""#!/usr/bin/env bash
echo "$*" >> "$CALLS"
case "$*" in
  logcat*) echo "device log line"; echo "F libc : Fatal signal 11"; exec sleep 30 ;;
  install*)
    n=$(grep -c '^install' "$CALLS")
    read -ra plan <<< "$INSTALLS"
    case "${plan[$((n - 1))]:-ok}" in
      hang) exec sleep 30 ;;
      refuse) echo "Failure [INSTALL_FAILED_OLDER_SDK]"; exit 1 ;;
      *) echo Success ;;
    esac ;;
  "shell am start"*) printf 'Status: %s\r\n' "$START" ;;
  "shell am instrument"*) printf '%b\r\n' "$RESULT"; exit "${INSTRUMENT_EXIT:-0}" ;;
  *) echo "state" ;;
esac
"""


def run(tmp_path: Path, **env: str):
    adb = tmp_path / "bin" / "adb"
    adb.parent.mkdir()
    adb.write_text(FAKE_ADB)
    adb.chmod(0o755)
    calls = tmp_path / "calls"
    calls.touch()
    defaults = {"INSTALLS": "", "START": "ok", "RESULT": r"Time: 1.2\n\nOK (1 test)"}
    proc = subprocess.run(
        ["bash", str(SCRIPT), "app.apk", "test.apk", "org.example.Test", str(tmp_path / "log")],
        env=os.environ
        | {"PATH": f"{adb.parent}:{os.environ['PATH']}", "CALLS": str(calls)}
        | {"INSTALL_TIMEOUT": "1", "TEST_TIMEOUT": "2"}
        | defaults
        | env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=25,
        check=False,
    )
    lines = calls.read_text().splitlines()
    installs = [line.split()[-1] for line in lines if line.startswith("install")]
    tests = [line for line in lines if line.startswith("shell am instrument")]
    return proc, installs, tests


def test_installs_each_apk_once_and_runs_the_test_once(tmp_path: Path) -> None:
    proc, installs, tests = run(tmp_path)
    assert proc.returncode == 0, proc.stdout
    assert installs == ["app.apk", "test.apk"]
    runner = "org.voxquieta.debug.test/org.voxquieta.app.HiltTestRunner"
    assert tests == [f"shell am instrument -w -e class org.example.Test {runner}"]
    assert "device log line" in (tmp_path / "log" / "logcat.txt").read_text()
    # A crash is always shown; the rest of the device log only when something went wrong.
    assert "Fatal signal 11" in proc.stdout
    assert "device log line" not in proc.stdout


@pytest.mark.parametrize(
    ("plan", "expected"),
    [
        ("hang ok ok", ["app.apk", "app.apk", "test.apk"]),
        ("ok hang ok", ["app.apk", "test.apk", "test.apk"]),
    ],
)
def test_a_hung_install_is_tried_once_more(tmp_path: Path, plan: str, expected: list[str]) -> None:
    proc, installs, tests = run(tmp_path, INSTALLS=plan)
    assert proc.returncode == 0, proc.stdout
    assert installs == expected
    assert len(tests) == 1
    assert "::warning::" in proc.stdout
    assert "device log line" in proc.stdout
    assert "dumpsys package" in (tmp_path / "log" / "install-hang-1.txt").read_text()


def test_two_hangs_fail_the_job(tmp_path: Path) -> None:
    proc, installs, tests = run(tmp_path, INSTALLS="hang hang ok")
    assert proc.returncode == 1
    assert installs == ["app.apk", "app.apk"]
    assert tests == []


def test_a_refused_install_is_not_retried(tmp_path: Path) -> None:
    proc, installs, tests = run(tmp_path, INSTALLS="refuse ok ok")
    assert proc.returncode == 1
    assert installs == ["app.apk"]
    assert tests == []


def test_an_app_that_does_not_start_fails(tmp_path: Path) -> None:
    proc, _, tests = run(tmp_path, START="timeout")
    assert proc.returncode == 1
    assert tests == []


@pytest.mark.parametrize(
    "env",
    [
        {"RESULT": r"FAILURES!!!\nTests run: 1,  Failures: 1"},
        {"RESULT": "OK (0 tests)"},
        {"RESULT": "INSTRUMENTATION_FAILED: org.voxquieta.debug.test"},
        {"RESULT": "", "INSTRUMENT_EXIT": "1"},
    ],
)
def test_a_failed_test_fails_the_job_and_is_never_repeated(
    tmp_path: Path, env: dict[str, str]
) -> None:
    # A hung install before it must not make the test repeatable either.
    proc, _, tests = run(tmp_path, INSTALLS="ok hang ok", **env)
    assert proc.returncode == 1, proc.stdout
    assert len(tests) == 1
    assert "device log line" in proc.stdout


def test_ci_uses_the_script_and_keeps_the_device_log() -> None:
    steps = JOB["steps"]
    emulator = next(s for s in steps if "android-emulator-runner" in s.get("uses", ""))
    script = emulator["with"]["script"].split()
    assert script[:2] == ["bash", "scripts/android_api_compat.sh"]
    assert "gradlew" not in emulator["with"]["script"]
    upload = next(s for s in steps if s.get("uses", "").startswith("actions/upload-artifact"))
    assert upload["if"] == "always()"
    assert upload["with"]["path"].rstrip("/") == script[-1]
    assert steps.index(upload) > steps.index(emulator)
    # Nothing around the script may repeat a failed test.
    assert not [s for s in steps if "retry" in s.get("uses", "") or s.get("continue-on-error")]
