#!/usr/bin/env python3
"""Tests for scripts/ios_pick_simulator.sh and the iOS CI app-tests job (BITB-428).

The picker runs against a stub ``xcrun`` that prints a fixed SDK version and simulator list, so no
Mac is needed.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "ios_pick_simulator.sh"
IOS_CI = ROOT / ".github" / "workflows" / "ios-ci.yml"


def _device(name: str, udid: str, available: bool = True) -> dict:
    return {"name": name, "udid": udid, "isAvailable": available, "state": "Shutdown"}


def _runtime(version: str) -> str:
    return "com.apple.CoreSimulator.SimRuntime.iOS-" + version.replace(".", "-")


DEVICES = {
    "devices": {
        _runtime("17.5"): [
            _device("iPhone 15", "IPHONE-17-5"),
            _device("iPad Air (5th generation)", "IPAD-17-5"),
        ],
        _runtime("18.2"): [
            _device("iPhone 16", "IPHONE-18-2"),
            _device("iPad Pro 11-inch (M4)", "IPAD-18-2"),
            _device("iPad mini (A17 Pro)", "IPAD-MINI-18-2"),
        ],
        _runtime("18.4"): [
            _device("iPhone 16e", "IPHONE-18-4"),
            _device("iPad Pro 13-inch (M4)", "IPAD-18-4"),
        ],
        _runtime("16.4"): [
            _device("iPhone 14", "IPHONE-16-4"),
            _device("iPad (10th generation)", "IPAD-16-4"),
        ],
        "com.apple.CoreSimulator.SimRuntime.tvOS-18-2": [_device("Apple TV", "TV-18-2")],
    }
}


def _run(tmp_path: Path, args: list[str], devices: dict = DEVICES, sdk: str = "18.2", env=None):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    fixture = tmp_path / "devices.json"
    fixture.write_text(json.dumps(devices))
    stub = bin_dir / "xcrun"
    stub.write_text(
        "#!/bin/sh\n"
        'case "$*" in\n'
        f'  *show-sdk-version*) echo "{sdk}" ;;\n'
        f'  *"simctl list devices"*) cat "{fixture}" ;;\n'
        "  *) exit 1 ;;\n"
        "esac\n"
    )
    stub.chmod(0o755)
    run_env = {k: v for k, v in os.environ.items() if not k.startswith("IOS_")}
    run_env["PATH"] = f"{bin_dir}{os.pathsep}{run_env['PATH']}"
    run_env.update(env or {})
    return subprocess.run(
        ["bash", str(SCRIPT), *args], capture_output=True, text=True, env=run_env, check=False
    )


def test_default_and_iphone_pick_the_newest_iphone_not_above_the_sdk(tmp_path):
    for args in ([], ["iphone"]):
        result = _run(tmp_path, args)
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == "IPHONE-18-2"


def test_ipad_picks_the_newest_ipad_not_above_the_sdk_and_never_an_iphone(tmp_path):
    result = _run(tmp_path, ["ipad"])
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().startswith("IPAD-")
    # iPad mini sorts after iPad Pro by name on the same runtime; the runtime (18.2, not 18.4 which
    # is above the SDK) is what matters, so either 18.2 iPad is a valid pick.
    assert result.stdout.strip() in {"IPAD-18-2", "IPAD-MINI-18-2"}


def test_a_newer_sdk_admits_the_newer_runtime(tmp_path):
    assert _run(tmp_path, ["ipad"], sdk="18.4").stdout.strip() == "IPAD-18-4"
    assert _run(tmp_path, ["iphone"], sdk="18.4").stdout.strip() == "IPHONE-18-4"


def test_runtimes_below_17_are_ignored(tmp_path):
    only_old = {"devices": {_runtime("16.4"): DEVICES["devices"][_runtime("16.4")]}}
    for family in ("iphone", "ipad"):
        result = _run(tmp_path, [family], devices=only_old)
        assert result.returncode == 1
        assert result.stdout.strip() == ""


def test_no_ipad_is_an_error_that_names_the_ipad(tmp_path):
    no_ipad = {"devices": {_runtime("18.2"): [_device("iPhone 16", "IPHONE-18-2")]}}
    result = _run(tmp_path, ["ipad"], devices=no_ipad)
    assert result.returncode == 1
    assert "iPad" in result.stderr
    assert _run(tmp_path, ["iphone"], devices=no_ipad).returncode == 0


def test_unavailable_devices_are_skipped(tmp_path):
    devices = {
        "devices": {
            _runtime("18.2"): [
                _device("iPad Pro 13-inch (M4)", "IPAD-BROKEN", available=False),
                _device("iPad Air 11-inch (M2)", "IPAD-OK"),
            ]
        }
    }
    assert _run(tmp_path, ["ipad"], devices=devices).stdout.strip() == "IPAD-OK"


def test_a_bad_argument_exits_2_with_usage(tmp_path):
    result = _run(tmp_path, ["watch"])
    assert result.returncode == 2
    assert "usage" in result.stderr


def test_the_environment_overrides_are_per_family(tmp_path):
    forced_ipad = _run(tmp_path, ["ipad"], env={"IOS_IPAD_SIMULATOR_UDID": "FORCED-IPAD"})
    assert forced_ipad.stdout.strip() == "FORCED-IPAD"
    # The iPhone override must not leak into the iPad pick, and the other way round.
    iphone_override = _run(tmp_path, ["ipad"], env={"IOS_SIMULATOR_UDID": "FORCED-IPHONE"})
    assert iphone_override.stdout.strip().startswith("IPAD-")
    forced_iphone = _run(tmp_path, ["iphone"], env={"IOS_SIMULATOR_UDID": "FORCED-IPHONE"})
    assert forced_iphone.stdout.strip() == "FORCED-IPHONE"
    ipad_override = _run(tmp_path, [], env={"IOS_IPAD_SIMULATOR_UDID": "FORCED-IPAD"})
    assert ipad_override.stdout.strip() == "IPHONE-18-2"


# ------------------------------------------------------------------ the app-tests job


@pytest.fixture(scope="module")
def app_tests():
    return yaml.safe_load(IOS_CI.read_text())["jobs"]["app-tests"]


def test_app_tests_picks_both_families(app_tests):
    runs = "\n".join(s.get("run", "") for s in app_tests["steps"])
    assert "ios_pick_simulator.sh iphone" in runs
    assert "ios_pick_simulator.sh ipad" in runs
    assert "SIM_UDID=" in runs and "IPAD_SIM_UDID=" in runs


def test_app_tests_builds_once_for_both_destinations(app_tests):
    builds = [s for s in app_tests["steps"] if "build-for-testing" in s.get("run", "")]
    assert len(builds) == 1
    run = builds[0]["run"]
    assert "id=$SIM_UDID" in run and "id=$IPAD_SIM_UDID" in run


def test_app_tests_runs_the_tests_once_per_family_with_separate_result_bundles(app_tests):
    tests = [s for s in app_tests["steps"] if "test-without-building" in s.get("run", "")]
    assert len(tests) == 2
    bundles = set()
    destinations = set()
    for step in tests:
        run = step["run"]
        bundles.add(next(p for p in run.split() if p.startswith("build/") and p.endswith(".xcresult")))
        destinations.add("IPAD_SIM_UDID" in run)
    assert len(bundles) == 2
    assert destinations == {True, False}
    upload = next(s for s in app_tests["steps"] if s["name"] == "Upload test results")
    for bundle in bundles:
        assert "ios/" + bundle in upload["with"]["path"]
