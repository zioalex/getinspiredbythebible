#!/usr/bin/env python3
"""Tests for scripts/ios_testflight.py, the TestFlight workflow, icon and privacy manifest
(BITB-087 slice 4)."""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import plistlib
import re
import stat
import struct
import sys
import zlib
from pathlib import Path

import pytest
import yaml

_SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = _SCRIPTS_DIR.parent
_spec = importlib.util.spec_from_file_location("ios_testflight", _SCRIPTS_DIR / "ios_testflight.py")
assert _spec is not None and _spec.loader is not None
mod = importlib.util.module_from_spec(_spec)
sys.modules["ios_testflight"] = mod
_spec.loader.exec_module(mod)

WORKFLOW = ROOT / ".github" / "workflows" / "ios-testflight.yml"
APP = ROOT / "ios" / "App" / "VoxQuieta"
ICONSET = APP / "Assets.xcassets" / "AppIcon.appiconset"

# Obviously fake, distinctive values so leak assertions are meaningful.
P8_TEXT = "-----BEGIN PRIVATE KEY-----\nFAKEKEYBODYZZZ\n-----END PRIVATE KEY-----\n"
GOOD = {
    "APPSTORE_ISSUER_ID": "12345678-1234-1234-1234-123456789abc",
    "APPSTORE_KEY_ID": "ABCDE12345",
    "APPSTORE_KEY_P8": base64.b64encode(P8_TEXT.encode()).decode(),
    "APPLE_TEAM_ID": "TEAM123456",
    "IOS_API_BASE_URL": "https://api.example.test",
    "IOS_TURNSTILE_SITE_KEY": "0xSITEKEYexample",
    "IOS_FRONTEND_URL": "https://www.example.test/app",
}


def run(argv, env, capsys):
    code = mod.main(argv, env)
    out = capsys.readouterr()
    return code, out.out, out.err


# ---------------------------------------------------------------- check-env


def test_check_env_ok(capsys):
    code, out, err = run(["check-env"], GOOD, capsys)
    assert code == 0 and err == ""


@pytest.mark.parametrize("name", mod.REQUIRED_NAMES)
@pytest.mark.parametrize("blank", ["", "   "])
def test_check_env_names_every_missing_or_empty(name, blank, capsys):
    env = {**GOOD, name: blank}
    code, out, err = run(["check-env"], env, capsys)
    assert code == 1
    assert name in err
    for other, value in GOOD.items():
        assert value not in out + err


def test_check_env_lists_all_missing(capsys):
    code, _, err = run(["check-env"], {}, capsys)
    assert code == 1
    for name in mod.REQUIRED_NAMES:
        assert name in err


@pytest.mark.parametrize(
    "name,bad",
    [
        ("APPLE_TEAM_ID", "short"),
        ("APPLE_TEAM_ID", "lowercase1"),
        ("APPSTORE_KEY_ID", "TOOLONGKEYID1"),
        ("APPSTORE_KEY_ID", "abcde12345"),
        ("APPSTORE_ISSUER_ID", "not-a-uuid-SECRETISSUER"),
        ("APPSTORE_KEY_P8", "%%%not-base64-SECRETP8%%%"),
        ("APPSTORE_KEY_P8", base64.b64encode(b"just text SECRETP8").decode()),
        ("IOS_API_BASE_URL", "http://api.example.test"),
        ("IOS_FRONTEND_URL", "https://"),
        ("IOS_TURNSTILE_SITE_KEY", "has space SECRETKEY"),
    ],
)
def test_check_env_malformed_never_leaks(name, bad, capsys):
    code, out, err = run(["check-env"], {**GOOD, name: bad}, capsys)
    assert code == 1
    assert name in err
    assert bad not in out + err
    assert "SECRET" not in out + err


# ------------------------------------------------------------ write-xcconfig


def test_write_xcconfig_good(tmp_path, capsys):
    path = tmp_path / "Local.xcconfig"
    code, _, _ = run(["write-xcconfig", str(path)], GOOD, capsys)
    assert code == 0
    text = path.read_text()
    assert "API_BASE_URL = https:/$()/api.example.test" in text
    assert "FRONTEND_URL = https:/$()/www.example.test/app" in text
    assert "TURNSTILE_SITE_KEY = 0xSITEKEYexample" in text
    assert "https://" not in text  # a double slash would start an xcconfig comment
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


@pytest.mark.parametrize(
    "value",
    [
        "https://a.example.test/x//y",
        "https://a.example.test/x///y",
        "https://a.example.test/x////y",
        "https://a.example.test/x/////y",
        "https://a.example.test",
        "0xSITE",
    ],
)
def test_double_slash_encoding_round_trips(value):
    encoded = mod.encode_xcconfig_value(value)
    assert "//" not in encoded
    assert encoded.replace("$()", "") == value


@pytest.mark.parametrize("name", ["IOS_API_BASE_URL", "IOS_FRONTEND_URL"])
@pytest.mark.parametrize(
    "bad",
    [
        "http://host.example.test",
        "ftp://host.example.test",
        "host.example.test",
        "https://",
        "https:///path",
        "https://host.example.test/a b",
        'https://host.example.test/"q"',
        "https://host.example.test/'q'",
        "https://host.example.test/a\\b",
        "https://host.example.test/$(X)",
        "https://host.example.test/a\nb",
        "https://host.example.test/a\tb",
        "",
    ],
)
def test_write_xcconfig_rejects_bad_urls(name, bad, tmp_path, capsys):
    path = tmp_path / "Local.xcconfig"
    code, out, err = run(["write-xcconfig", str(path)], {**GOOD, name: bad}, capsys)
    assert code == 1
    assert name in err
    assert bad.strip() == "" or bad not in out + err
    assert not path.exists()


@pytest.mark.parametrize("bad", ["a b", 'a"b', "a'b", "a\\b", "a$b", "a\nb", ""])
def test_write_xcconfig_rejects_bad_site_key(bad, tmp_path, capsys):
    path = tmp_path / "Local.xcconfig"
    code, _, err = run(
        ["write-xcconfig", str(path)], {**GOOD, "IOS_TURNSTILE_SITE_KEY": bad}, capsys
    )
    assert code == 1
    assert "IOS_TURNSTILE_SITE_KEY" in err
    assert not path.exists()


# ------------------------------------------------------------ export-options


@pytest.mark.parametrize("destination", ["upload", "export"])
def test_export_options(destination, tmp_path, capsys):
    path = tmp_path / "ExportOptions.plist"
    code, _, _ = run(["export-options", str(path), "--destination", destination], GOOD, capsys)
    assert code == 0
    data = plistlib.loads(path.read_bytes())
    assert data == {
        "method": "app-store-connect",
        "teamID": "TEAM123456",
        "signingStyle": "automatic",
        "destination": destination,
        "uploadSymbols": True,
        "manageAppVersionAndBuildNumber": False,
    }


def test_export_options_rejects_bad_team(tmp_path, capsys):
    code, _, err = run(
        ["export-options", str(tmp_path / "x.plist"), "--destination", "upload"],
        {"APPLE_TEAM_ID": "bad"},
        capsys,
    )
    assert code == 1 and "APPLE_TEAM_ID" in err


# -------------------------------------------------------------- build-number


@pytest.mark.parametrize(
    "run_no,attempt,expected",
    [("1", "1", 11), ("41", "1", 411), ("41", "2", 412), ("42", "1", 421), ("100", "9", 1009)],
)
def test_build_number(run_no, attempt, expected, capsys):
    env = {"GITHUB_RUN_NUMBER": run_no, "GITHUB_RUN_ATTEMPT": attempt}
    code, out, _ = run(["build-number"], env, capsys)
    assert code == 0 and out.strip() == str(expected)


def test_build_number_monotonic_across_attempts_and_runs():
    seq = [
        mod.build_number({"GITHUB_RUN_NUMBER": str(r), "GITHUB_RUN_ATTEMPT": str(a)})
        for r in range(1, 30)
        for a in range(1, 10)
    ]
    assert seq == sorted(seq) and len(set(seq)) == len(seq)


@pytest.mark.parametrize(
    "run_no,attempt",
    [
        ("5", "10"),
        ("5", "0"),
        ("0", "1"),
        ("x", "1"),
        ("5", ""),
        ("", "1"),
        ("-3", "1"),
        ("1.5", "1"),
    ],
)
def test_build_number_rejects_bad_input(run_no, attempt, capsys):
    code, _, err = run(
        ["build-number"], {"GITHUB_RUN_NUMBER": run_no, "GITHUB_RUN_ATTEMPT": attempt}, capsys
    )
    assert code == 1 and "GITHUB_RUN" in err


# ----------------------------------------------------------------- write-key


@pytest.mark.parametrize("umask", [0o000, 0o022, 0o077])
def test_write_key_mode_is_0600_regardless_of_umask(umask, tmp_path, capsys):
    old = os.umask(umask)
    try:
        code, out, _ = run(["write-key", str(tmp_path / "keys")], GOOD, capsys)
    finally:
        os.umask(old)
    assert code == 0
    path = Path(out.strip())
    assert path.name == "AuthKey_ABCDE12345.p8"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert path.read_text() == P8_TEXT
    assert "FAKEKEYBODYZZZ" not in out


def test_write_key_overwrites_existing_loose_file(tmp_path, capsys):
    target = tmp_path / "AuthKey_ABCDE12345.p8"
    target.write_text("old")
    target.chmod(0o644)
    code, _, _ = run(["write-key", str(tmp_path)], GOOD, capsys)
    assert code == 0 and stat.S_IMODE(target.stat().st_mode) == 0o600


def test_write_key_rejects_bad_p8(tmp_path, capsys):
    code, out, err = run(["write-key", str(tmp_path)], {**GOOD, "APPSTORE_KEY_P8": "@@@@"}, capsys)
    assert code == 1 and "APPSTORE_KEY_P8" in err
    assert list(tmp_path.iterdir()) == []


# ------------------------------------------------------------ workflow shape


@pytest.fixture(scope="module")
def workflow():
    return yaml.safe_load(WORKFLOW.read_text())


def _on(workflow):
    return workflow.get("on", workflow.get(True))


def _steps(workflow):
    return workflow["jobs"]["testflight"]["steps"]


def test_workflow_dispatch_only(workflow):
    triggers = _on(workflow)
    assert set(triggers) == {"workflow_dispatch"}
    dry = triggers["workflow_dispatch"]["inputs"]["dry_run"]
    assert dry["type"] == "boolean" and dry["default"] is False
    assert "pull_request_target" not in WORKFLOW.read_text()


def test_workflow_permissions_concurrency_runner(workflow):
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["concurrency"]["group"] == "ios-testflight"
    assert workflow["concurrency"]["cancel-in-progress"] is False
    job = workflow["jobs"]["testflight"]
    assert job["runs-on"] == "macos-15-intel"
    assert job["timeout-minutes"] == 60


def test_no_secret_or_input_interpolated_in_run_blocks(workflow):
    for step in _steps(workflow):
        run_text = step.get("run", "")
        assert "${{" not in run_text, step.get("name")
    assert "set -x" not in WORKFLOW.read_text()


def test_secrets_only_via_env(workflow):
    for step in _steps(workflow):
        for key in ("with", "run"):
            assert "secrets." not in json.dumps(step.get(key, "")), step.get("name")


def test_cleanup_step_always_runs_last(workflow):
    last = _steps(workflow)[-1]
    assert last["if"] == "always()"
    assert re.search(r'rm -rf "\$RUNNER_TEMP/asc"', last["run"])
    assert "ios/Config/Local.xcconfig" in last["run"]
    assert "ExportOptions.plist" in last["run"]


def test_logs_uploaded_on_failure_with_short_retention(workflow):
    upload = [s for s in _steps(workflow) if "upload-artifact" in s.get("uses", "")]
    assert len(upload) == 1
    assert upload[0]["if"] == "failure() && steps.scrub.outcome == 'success'"
    assert upload[0]["with"]["retention-days"] <= 7


def _xcodebuild_commands(workflow):
    """Each xcodebuild invocation (backslash continuations joined) as one string."""
    commands = []
    for step in _steps(workflow):
        joined = step.get("run", "").replace("\\\n", " ")
        commands += [
            ln.strip() for ln in joined.splitlines() if ln.strip().startswith("xcodebuild ")
        ]
    return commands


def test_each_xcodebuild_command_has_signing_and_auth_flags(workflow):
    commands = _xcodebuild_commands(workflow)
    archive = [c for c in commands if " archive " in c]
    export = [c for c in commands if "-exportArchive" in c]
    assert len(archive) == 1 and len(export) == 1
    for cmd in (archive[0], export[0]):
        for flag in (
            "-allowProvisioningUpdates",
            "-authenticationKeyPath",
            "-authenticationKeyID",
            "-authenticationKeyIssuerID",
        ):
            assert flag in cmd
    assert "-exportOptionsPlist" in export[0]
    for token in ("CURRENT_PROJECT_VERSION=", "DEVELOPMENT_TEAM=", "-configuration Release"):
        assert token in archive[0]


def test_no_secret_names_in_job_level_env(workflow):
    job = workflow["jobs"]["testflight"]
    assert "env" not in job or not set(job["env"]) & set(mod.REQUIRED_NAMES)
    assert "env" not in workflow
    assert "runner." not in json.dumps(job.get("env", {}))


def test_no_xtrace_anywhere():
    text = WORKFLOW.read_text()
    assert not re.search(r"set\s+-\w*x|xtrace|bash\s+-\w*x", text)


def test_key_dir_comes_from_runner_temp_not_workspace(workflow):
    paths = next(s for s in _steps(workflow) if s["name"] == "Set working paths")["run"]
    assert "ASC_DIR=$RUNNER_TEMP/asc" in paths
    assert "GITHUB_WORKSPACE" not in WORKFLOW.read_text()
    assert "github.workspace" not in WORKFLOW.read_text()


def test_checkout_does_not_persist_credentials(workflow):
    checkout = next(s for s in _steps(workflow) if s.get("uses", "").startswith("actions/checkout"))
    assert checkout["with"]["persist-credentials"] is False


def test_scrub_step_gates_the_log_upload(workflow):
    steps = _steps(workflow)
    scrub = next(s for s in steps if s.get("id") == "scrub")
    assert scrub["if"] == "failure()"
    assert "scrub-logs" in scrub["run"]
    names = ("APPSTORE_ISSUER_ID", "APPSTORE_KEY_ID", "APPLE_TEAM_ID")
    assert all(n in scrub["env"] for n in names)
    upload = next(s for s in steps if "upload-artifact" in s.get("uses", ""))
    assert upload["if"] == "failure() && steps.scrub.outcome == 'success'"
    assert steps.index(scrub) < steps.index(upload)


def test_destination_comes_from_helper(workflow):
    step = next(s for s in _steps(workflow) if s["name"] == "Write export options")
    assert "ios_testflight.py destination" in step["run"]
    assert step["env"]["DRY_RUN"] == "${{ inputs.dry_run }}"


def test_xcode_selection_step(workflow):
    steps = _steps(workflow)
    step = next(s for s in steps if s["name"] == "Select Xcode")
    assert "pick-xcode" in step["run"] and "xcode-select -s" in step["run"]
    assert step["env"] == {"XCODE_VERSION": "${{ inputs.xcode_version }}"}
    assert _on(workflow)["workflow_dispatch"]["inputs"]["xcode_version"]["type"] == "string"


def test_archive_contents_check_after_archive(workflow):
    steps = _steps(workflow)
    names = [s["name"] for s in steps]
    check = steps[names.index("Check archive contents")]
    assert (
        names.index("Archive")
        < names.index("Check archive contents")
        < names.index("Export (and upload unless dry run)")
    )
    assert "PrivacyInfo.xcprivacy" in check["run"] and "Assets.car" in check["run"]


def test_actionlint_job_lints_only_the_testflight_workflow():
    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "scripts-tests.yml").read_text())
    run_text = json.dumps(ci["jobs"])
    assert "actionlint-py==" in run_text
    assert "actionlint .github/workflows/ios-testflight.yml" in run_text


# ------------------------------------------------- destination, scrub, xcode


@pytest.mark.parametrize("raw,expected", [("true", "export"), ("false", "upload")])
def test_destination_maps_dry_run(raw, expected, capsys):
    code, out, _ = run(["destination"], {"DRY_RUN": raw}, capsys)
    assert code == 0 and out.strip() == expected


@pytest.mark.parametrize("raw", ["True", "FALSE", "", " true", "1", "0", "yes", "null"])
def test_destination_fails_closed(raw, capsys):
    code, out, err = run(["destination"], {"DRY_RUN": raw}, capsys)
    assert code == 1 and out == "" and "DRY_RUN" in err


def test_destination_missing_env_fails_closed(capsys):
    assert run(["destination"], {}, capsys)[0] == 1


def test_check_env_success_prints_no_value(capsys):
    code, out, err = run(["check-env"], GOOD, capsys)
    assert code == 0
    for value in GOOD.values():
        assert value not in out + err
    assert GOOD["APPSTORE_KEY_ID"] not in out + err


SCRUB_ENV = {k: GOOD[k] for k in ("APPSTORE_KEY_ID", "APPSTORE_ISSUER_ID", "APPLE_TEAM_ID")}


def test_scrub_logs_case_variants_and_multiple(tmp_path, capsys):
    log = tmp_path / "sub" / "a.log"
    log.parent.mkdir()
    key, issuer, team = (SCRUB_ENV[k] for k in SCRUB_ENV)
    log.write_text(f"{key} {key.lower()} x{issuer.upper()}y team={team} {team.lower()}\nok line\n")
    code, out, err = run(["scrub-logs", str(tmp_path)], SCRUB_ENV, capsys)
    assert code == 0
    text = log.read_text()
    for value in (key, issuer, team):
        assert value.lower() not in text.lower()
    assert text.count("***") == 5 and "ok line" in text
    assert key not in out + err


def test_scrub_logs_binary_safe(tmp_path, capsys):
    blob = tmp_path / "b.bin"
    blob.write_bytes(b"\xff\xfe\x00" + SCRUB_ENV["APPLE_TEAM_ID"].encode() + b"\x80")
    code, _, _ = run(["scrub-logs", str(tmp_path)], SCRUB_ENV, capsys)
    assert code == 0
    assert blob.read_bytes() == b"\xff\xfe\x00***\x80"


def test_scrub_logs_missing_dir_is_ok(tmp_path, capsys):
    assert run(["scrub-logs", str(tmp_path / "nope")], SCRUB_ENV, capsys)[0] == 0


@pytest.mark.parametrize("name", list(SCRUB_ENV))
def test_scrub_logs_requires_every_identifier(name, tmp_path, capsys):
    env = {k: v for k, v in SCRUB_ENV.items() if k != name}
    code, _, err = run(["scrub-logs", str(tmp_path)], env, capsys)
    assert code == 1 and name in err


def test_scrub_logs_reports_unprocessable_file(tmp_path, capsys, monkeypatch):
    (tmp_path / "locked.log").write_text(SCRUB_ENV["APPLE_TEAM_ID"])

    def boom(self):
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "read_bytes", boom)
    code, _, err = run(["scrub-logs", str(tmp_path)], SCRUB_ENV, capsys)
    assert code == 1 and "could not be scrubbed" in err


def _fake_apps(root, names):
    for n in names:
        (root / n).mkdir()


def test_pick_xcode_highest_numeric_not_lexical(tmp_path):
    _fake_apps(
        tmp_path, ["Xcode_16.4.app", "Xcode_16.10.app", "Xcode_15.4.app", "Xcode_26.0_beta.app"]
    )
    (tmp_path / "Xcode.app").mkdir()
    assert mod.pick_xcode(tmp_path).name == "Xcode_16.10.app"


def test_pick_xcode_requested(tmp_path):
    _fake_apps(tmp_path, ["Xcode_16.4.app", "Xcode_15.4.app"])
    assert mod.pick_xcode(tmp_path, "15.4").name == "Xcode_15.4.app"


@pytest.mark.parametrize("requested", ["17.0", "16.4; rm -rf /", "../x", "16..4", "abc"])
def test_pick_xcode_rejects_missing_or_malformed(requested, tmp_path):
    _fake_apps(tmp_path, ["Xcode_16.4.app"])
    with pytest.raises(mod.ConfigError):
        mod.pick_xcode(tmp_path, requested)


def test_pick_xcode_none_installed(tmp_path):
    with pytest.raises(mod.ConfigError):
        mod.pick_xcode(tmp_path)


def test_pick_xcode_cli(tmp_path, capsys):
    _fake_apps(tmp_path, ["Xcode_16.4.app"])
    code, out, _ = run(["pick-xcode", "--root", str(tmp_path)], {}, capsys)
    assert code == 0 and out.strip().endswith("Xcode_16.4.app")


# ------------------------------------------------------------- icon, privacy


def _png_chunks(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, chunks = 8, []
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos : pos + 8])
        body = data[pos + 8 : pos + 8 + length]
        (crc,) = struct.unpack(">I", data[pos + 8 + length : pos + 12 + length])
        assert crc == zlib.crc32(kind + body), kind
        chunks.append((kind, body))
        pos += 12 + length
    return chunks


def test_app_icon_is_opaque_1024_square():
    chunks = _png_chunks((ICONSET / "AppIcon-1024.png").read_bytes())
    kinds = [k for k, _ in chunks]
    assert kinds[0] == b"IHDR" and kinds[-1] == b"IEND"
    width, height, depth, color_type, _, _, _ = struct.unpack(">IIBBBBB", chunks[0][1])
    assert (width, height) == (1024, 1024)
    assert depth == 8
    assert color_type in (0, 2)  # grayscale or RGB, never 4 (gray+alpha) or 6 (RGBA)
    assert b"tRNS" not in kinds


def test_app_icon_pillow_cross_check():
    pil_image = pytest.importorskip("PIL.Image")
    img = pil_image.open(ICONSET / "AppIcon-1024.png")
    assert img.size == (1024, 1024) and img.mode in ("RGB", "L")


def test_icon_contents_json_shape():
    data = json.loads((ICONSET / "Contents.json").read_text())
    assert data["images"] == [
        {
            "filename": "AppIcon-1024.png",
            "idiom": "universal",
            "platform": "ios",
            "size": "1024x1024",
        }
    ]
    assert data["info"] == {"author": "xcode", "version": 1}
    catalog = json.loads((APP / "Assets.xcassets" / "Contents.json").read_text())
    assert catalog["info"] == {"author": "xcode", "version": 1}


def test_privacy_manifest():
    data = plistlib.loads((APP / "PrivacyInfo.xcprivacy").read_bytes())
    assert data["NSPrivacyTracking"] is False
    assert data["NSPrivacyTrackingDomains"] == []
    assert data["NSPrivacyCollectedDataTypes"] == []
    assert data["NSPrivacyAccessedAPITypes"] == [
        {
            "NSPrivacyAccessedAPIType": "NSPrivacyAccessedAPICategoryUserDefaults",
            "NSPrivacyAccessedAPITypeReasons": ["CA92.1"],
        }
    ]


def test_project_yml_wires_app_icon():
    spec = yaml.safe_load((ROOT / "ios" / "project.yml").read_text())
    base = spec["targets"]["VoxQuieta"]["settings"]["base"]
    assert base["ASSETCATALOG_COMPILER_APPICON_NAME"] == "AppIcon"
    assert "ASSETCATALOG_COMPILER_APPICON_NAME" not in str(spec["targets"]["VoxQuietaTests"])
