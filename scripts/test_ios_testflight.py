#!/usr/bin/env python3
"""Tests for scripts/ios_testflight.py, the TestFlight workflow, icon and privacy manifest
(BITB-087 slice 4)."""

from __future__ import annotations

import base64
import fnmatch
import importlib.util
import json
import os
import plistlib
import re
import shlex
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
# Built from parts so the detect-private-key hook does not flag this test file.
P8_TEXT = "-----BEGIN " + "PRIVATE KEY-----\nFAKEKEYBODYZZZ\n-----END " + "PRIVATE KEY-----\n"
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


def test_build_number_is_the_current_unix_time(capsys):
    import time

    before = int(time.time())
    code, out, _ = run(["build-number"], {}, capsys)
    after = int(time.time())
    assert code == 0 and before <= int(out.strip()) <= after


def test_build_number_rises_with_time_and_beats_every_run_number_build():
    # The old scheme was run number * 10 + attempt (about 350 in December 2026).
    old_max = 1_000 * 10 + 9
    seq = [mod.build_number(t) for t in range(1_767_000_000, 1_767_000_100, 7)]
    assert seq == sorted(seq) and len(set(seq)) == len(seq)
    assert min(seq) > old_max


@pytest.mark.parametrize("now", [0, 1, 351, 999_999_999, -5])
def test_build_number_refuses_a_wrong_clock(now):
    with pytest.raises(mod.ConfigError):
        mod.build_number(now)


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


def test_triggers_are_manual_dispatch_push_to_main_and_release_tags_only(workflow):
    triggers = _on(workflow)
    assert set(triggers) == {"workflow_dispatch", "push"}
    dry = triggers["workflow_dispatch"]["inputs"]["dry_run"]
    assert dry["type"] == "boolean" and dry["default"] is False
    assert triggers["push"]["branches"] == ["main"]
    # BITB-088: release-please's vX.Y.Z tag uploads too; nothing else (no branch glob, no pull_request).
    assert triggers["push"]["tags"] == ["v[0-9]+.[0-9]+.[0-9]+"]
    text = WORKFLOW.read_text()
    assert "pull_request" not in text  # also rules out pull_request_target


def test_push_paths_cover_the_app_and_exclude_tests_docs_and_this_workflow(workflow):
    paths = _on(workflow)["push"]["paths"]
    positive = [p for p in paths if not p.startswith("!")]
    negative = [p[1:] for p in paths if p.startswith("!")]
    assert set(positive) == {
        "ios/App/**",
        "ios/VoxQuietaCore/**",
        "ios/project.yml",
        "ios/Config/**",
        "ios/Localization/**",
        "release-notes/**",
        ".release-please-manifest.json",
    }
    assert set(negative) == {"ios/App/VoxQuietaTests/**", "ios/VoxQuietaCore/Tests/**"}
    # A change to the README, the helper script or this workflow must not upload a build.
    for not_triggering in ("ios/README.md", ".github/workflows/ios-testflight.yml"):
        assert not any(fnmatch.fnmatch(not_triggering, p) for p in positive)
    # Every positive pattern is a real location in the repository.
    for pattern in positive:
        assert (ROOT / pattern.replace("**", "").rstrip("/")).exists(), pattern


def test_an_automatic_run_never_is_a_dry_run_and_can_be_skipped(workflow):
    job = workflow["jobs"]["testflight"]
    assert "github.event_name == 'workflow_dispatch'" in job["if"]
    assert "[skip testflight]" in job["if"]
    export = next(s for s in _steps(workflow) if s["name"] == "Write export options")
    expression = export["env"]["DRY_RUN"]
    # inputs.dry_run is empty on a push, so the expression must still yield exactly true/false.
    assert expression == "${{ inputs.dry_run == true && 'true' || 'false' }}"


def test_workflow_permissions_concurrency_runner(workflow):
    assert workflow["permissions"] == {"contents": "read"}
    # A tag gets its own group so a later push to main cannot replace a queued release upload.
    assert workflow["concurrency"]["group"] == (
        "ios-testflight${{ github.ref_type == 'tag' && format('-{0}', github.ref_name) || '' }}"
    )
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


def _paths_step_run(workflow):
    return next(st for st in _steps(workflow) if st["name"] == "Set working paths")["run"]


def _rm_lines(run_text):
    return [ln.strip() for ln in run_text.splitlines() if ln.strip().startswith("rm ")]


def test_cleanup_step_always_runs_last(workflow):
    last = _steps(workflow)[-1]
    assert last["if"] == "always()"
    paths = _paths_step_run(workflow)
    # The removed locations must be exactly the ones the earlier steps created.
    assert "ASC_DIR=$RUNNER_TEMP/asc" in paths
    assert "EXPORT_OPTIONS=$RUNNER_TEMP/ExportOptions.plist" in paths
    rms = _rm_lines(last["run"])
    assert 'rm -rf "$RUNNER_TEMP/asc"' in rms
    assert 'rm -f ios/Config/Local.xcconfig "$RUNNER_TEMP/ExportOptions.plist"' in rms
    assert not any(ln.startswith("echo") for ln in last["run"].splitlines())


def test_logs_uploaded_on_failure_with_short_retention(workflow):
    upload = [s for s in _steps(workflow) if "upload-artifact" in s.get("uses", "")]
    assert len(upload) == 1
    assert upload[0]["if"] == "failure() && steps.scrub.outcome == 'success'"
    assert upload[0]["with"]["retention-days"] <= 7


def test_scrub_and_upload_use_the_same_log_dir(workflow):
    steps = _steps(workflow)
    scrub = next(s for s in steps if s.get("id") == "scrub")
    upload = next(s for s in steps if "upload-artifact" in s.get("uses", ""))
    assert 'scrub-logs "${LOG_DIR:?}"' in scrub["run"]
    assert upload["with"]["path"] == "${{ env.LOG_DIR }}"
    log_dir = re.search(
        r"^echo \"LOG_DIR=(.*)\"$", _paths_step_run(workflow).replace("  ", ""), re.M
    )
    assert log_dir and log_dir.group(1) == "$RUNNER_TEMP/xcodebuild-logs"
    assert "runner.temp }}\n" not in json.dumps(upload["with"])


def _xcodebuild_commands(workflow):
    """Each xcodebuild invocation (backslash continuations joined) as one string."""
    commands = []
    for step in _steps(workflow):
        joined = step.get("run", "").replace("\\\n", " ")
        commands += [
            ln.strip() for ln in joined.splitlines() if ln.strip().startswith("xcodebuild ")
        ]
    return commands


def _xcodebuild_steps(workflow):
    return [
        st
        for st in _steps(workflow)
        if " archive " in st.get("run", "") or "-exportArchive" in st.get("run", "")
    ]


def test_archive_is_unsigned_and_export_signs_with_auth_flags(workflow):
    commands = _xcodebuild_commands(workflow)
    archive = [shlex.split(c) for c in commands if " archive " in c]
    export = [shlex.split(c) for c in commands if "-exportArchive" in c]
    assert len(archive) == 1 and len(export) == 1
    # Archive: unsigned. Automatic signing at archive time creates an Apple Development
    # certificate on the throwaway runner (key lost with the machine) and the next run fails with
    # "Revoke certificate" (2026-12-18).
    for token in ("CODE_SIGNING_ALLOWED=NO", "CODE_SIGNING_REQUIRED=NO"):
        assert token in archive[0]
    for banned in (
        "-allowProvisioningUpdates",
        "-authenticationKeyPath",
        "CODE_SIGN_STYLE=Automatic",
    ):
        assert banned not in archive[0]
    assert "Release" == archive[0][archive[0].index("-configuration") + 1]
    assert any(t.startswith("CURRENT_PROJECT_VERSION=") for t in archive[0])
    # Export: signs with the cloud-managed distribution certificate through the API key.
    for flag in (
        "-allowProvisioningUpdates",
        "-authenticationKeyPath",
        "-authenticationKeyID",
        "-authenticationKeyIssuerID",
    ):
        assert flag in export[0]  # whole-token match, not a substring
    assert export[0][export[0].index("-authenticationKeyPath") + 1] == "$ASC_KEY_PATH"
    assert export[0][export[0].index("-authenticationKeyID") + 1] == "$APPSTORE_KEY_ID"
    assert export[0][export[0].index("-authenticationKeyIssuerID") + 1] == "$APPSTORE_ISSUER_ID"
    assert "-exportOptionsPlist" in export[0]


def test_xcodebuild_steps_receive_identifiers_from_secrets(workflow):
    by_name = {st["name"]: st for st in _xcodebuild_steps(workflow)}
    assert set(by_name) == {"Archive", "Export (and upload unless dry run)"}
    for var in ("APPSTORE_KEY_ID", "APPSTORE_ISSUER_ID"):
        assert by_name["Export (and upload unless dry run)"]["env"][var] == (
            "${{ secrets." + var + " }}"
        )
    # The unsigned archive step needs no Apple credentials at all.
    for var in ("APPSTORE_KEY_ID", "APPSTORE_ISSUER_ID", "APPLE_TEAM_ID"):
        assert var not in by_name["Archive"].get("env", {})


def test_pipefail_is_in_effect_for_xcodebuild_steps(workflow):
    shell = workflow["defaults"]["run"]["shell"]
    assert shell == "bash -eo pipefail {0}"
    for step in _xcodebuild_steps(workflow):
        assert "shell" not in step  # no step may override the pipefail default
        assert "| tee " in step["run"]  # the pipe the default protects


def test_no_secret_names_in_job_level_env(workflow):
    job = workflow["jobs"]["testflight"]
    assert "env" not in job or not set(job["env"]) & set(mod.REQUIRED_NAMES)
    assert "env" not in workflow
    assert "runner." not in json.dumps(job.get("env", {}))
    assert "secrets." not in json.dumps(job.get("env", {}))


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


def _destination_wiring_ok(run_text):
    assigned = 'DESTINATION="$(python3 scripts/ios_testflight.py destination)"' in run_text
    passed = 'export-options "$EXPORT_OPTIONS" --destination "$DESTINATION"' in run_text
    hard_coded = re.search(r"--destination\s+[\"']?(upload|export)\b", run_text)
    return assigned and passed and not hard_coded


def test_destination_comes_from_helper(workflow):
    step = next(s for s in _steps(workflow) if s["name"] == "Write export options")
    assert _destination_wiring_ok(step["run"])
    assert step["env"]["DRY_RUN"] == "${{ inputs.dry_run == true && 'true' || 'false' }}"
    assert not re.search(r"--destination\s+[\"']?(upload|export)\b", WORKFLOW.read_text())


@pytest.mark.parametrize(
    "old,new",
    [
        ('--destination "$DESTINATION"', "--destination upload"),
        ('--destination "$DESTINATION"', '--destination "export"'),
        (
            'DESTINATION="$(python3 scripts/ios_testflight.py destination)"',
            "DESTINATION=upload",
        ),
    ],
)
def test_destination_wiring_mutants_are_caught(workflow, old, new):
    step = next(s for s in _steps(workflow) if s["name"] == "Write export options")
    assert old in step["run"]
    assert not _destination_wiring_ok(step["run"].replace(old, new))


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
    run_text = check["run"]
    assert 'APP="$ARCHIVE_PATH/Products/Applications/VoxQuieta.app"' in run_text
    assert "find " not in run_text  # explicit paths under the one app bundle
    loop = re.search(r"for NAME in (.*?); do", run_text)
    assert loop and loop.group(1).split() == ["PrivacyInfo.xcprivacy", "Assets.car"]
    assert '[ ! -f "$APP/$NAME" ]' in run_text
    failure_branch = run_text.split("then", 1)[1].split("fi", 1)[0]
    assert re.search(r"^\s*exit 1$", failure_branch, re.M)


def test_actionlint_job_lints_only_the_testflight_workflow():
    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "scripts-tests.yml").read_text())
    job = ci["jobs"]["actionlint-ios-testflight"]
    run_text = json.dumps(job)
    assert "actionlint-py==" in run_text
    assert [s["run"] for s in job["steps"] if "run" in s][-1] == (
        "actionlint .github/workflows/ios-testflight.yml"
    )
    assert "|| true" not in run_text and "continue-on-error" not in run_text
    assert "continue-on-error" not in json.dumps(job.get("steps"))


def test_check_env_runs_before_toolchain_setup(workflow):
    names = [s["name"] for s in _steps(workflow)]
    assert names.index("Check secrets and variables") < names.index("Select Xcode")
    assert names.index("Select Xcode") < names.index("Install XcodeGen")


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
        tmp_path,
        ["Xcode_16.4.app", "Xcode_16.10.app", "Xcode_15.4.app", "Xcode_26.0_beta.app"],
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
    # The five collected types are pinned by test_ios_privacy_manifest.py.
    assert len(data["NSPrivacyCollectedDataTypes"]) == 5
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


@pytest.mark.parametrize("name", ["APPSTORE_KEY_ID", "APPSTORE_ISSUER_ID", "APPLE_TEAM_ID"])
@pytest.mark.parametrize("pad", [" {}", "{} ", "{}\n", "\t{}", "{}\r\n"])
def test_check_env_rejects_identifier_whitespace_without_stripping(name, pad, capsys):
    padded = pad.format(GOOD[name])
    code, out, err = run(["check-env"], {**GOOD, name: padded}, capsys)
    assert code == 1 and name in err
    assert GOOD[name] not in out + err


@pytest.mark.parametrize("name", ["APPSTORE_KEY_ID", "APPLE_TEAM_ID"])
def test_check_env_rejects_embedded_whitespace(name, capsys):
    value = GOOD[name][:5] + " " + GOOD[name][5:]
    code, _, err = run(["check-env"], {**GOOD, name: value}, capsys)
    assert code == 1 and name in err


@pytest.mark.parametrize(
    "bad",
    [
        "16.4;ls",
        "16.4&x",
        "16.4|x",
        "$(id)",
        "16 .4",
        "16.4\n",
        " 16.4",
        "16.4 ",
        "`id`",
        "16.",
        ".4",
        "\u0661\u0666",
    ],
)
def test_xcode_version_validator_rejects_shell_metacharacters(bad, tmp_path):
    (tmp_path / "Xcode_16.4.app").mkdir()
    with pytest.raises(mod.ConfigError):
        mod.pick_xcode(tmp_path, bad)


def test_xcode_app_name_regex_is_ascii_only(tmp_path):
    (tmp_path / "Xcode_\u0661\u0666.app").mkdir()
    with pytest.raises(mod.ConfigError):
        mod.pick_xcode(tmp_path)


def test_project_yml_declares_iphone_and_ipad():
    spec = yaml.safe_load((ROOT / "ios" / "project.yml").read_text())
    assert spec["settings"]["base"]["TARGETED_DEVICE_FAMILY"] == "1,2"
    app = spec["targets"]["VoxQuieta"]["settings"]["base"]
    assert app["TARGETED_DEVICE_FAMILY"] == "1,2"


def test_project_yml_declares_four_ipad_orientations_and_multitasking():
    spec = yaml.safe_load((ROOT / "ios" / "project.yml").read_text())
    props = spec["targets"]["VoxQuieta"]["info"]["properties"]
    assert props["UISupportedInterfaceOrientations"] == ["UIInterfaceOrientationPortrait"]
    assert sorted(props["UISupportedInterfaceOrientations~ipad"]) == sorted(mod.IPAD_ORIENTATIONS)
    assert len(props["UISupportedInterfaceOrientations~ipad"]) == 4
    assert props["UIRequiresFullScreen"] is False


def _universal_info():
    return {
        "UIDeviceFamily": [1, 2],
        "UISupportedInterfaceOrientations": ["UIInterfaceOrientationPortrait"],
        "UISupportedInterfaceOrientations~ipad": list(mod.IPAD_ORIENTATIONS),
        "UIRequiresFullScreen": False,
    }


def _write_plist(path, info, fmt=plistlib.FMT_BINARY):
    path.write_bytes(plistlib.dumps(info, fmt=fmt))
    return path


def test_check_device_family_accepts_a_universal_archive(tmp_path, capsys):
    plist = _write_plist(tmp_path / "Info.plist", _universal_info())
    code, out, err = run(["check-device-family", str(plist)], {}, capsys)
    assert code == 0, err
    assert "ok:" in out and err == ""


def test_check_device_family_accepts_an_xml_plist_without_the_full_screen_key(tmp_path, capsys):
    info = _universal_info()
    del info["UIRequiresFullScreen"]
    plist = _write_plist(tmp_path / "Info.plist", info, fmt=plistlib.FMT_XML)
    code, _out, err = run(["check-device-family", str(plist)], {}, capsys)
    assert code == 0, err


def _without(key):
    info = _universal_info()
    del info[key]
    return info


def _with(**changes):
    info = _universal_info()
    info.update(changes)
    return info


@pytest.mark.parametrize(
    ("info", "fragment"),
    [
        (_with(UIDeviceFamily=[1]), "does not contain 2"),
        (_with(UIDeviceFamily=[2]), "does not contain 1"),
        (
            _without("UISupportedInterfaceOrientations~ipad"),
            "UISupportedInterfaceOrientations~ipad",
        ),
        (
            _with(**{"UISupportedInterfaceOrientations~ipad": list(mod.IPAD_ORIENTATIONS[:3])}),
            "UIInterfaceOrientationLandscapeRight",
        ),
        (_with(UIRequiresFullScreen=True), "UIRequiresFullScreen"),
        (
            _with(
                UISupportedInterfaceOrientations=[
                    "UIInterfaceOrientationPortrait",
                    "UIInterfaceOrientationLandscapeLeft",
                ]
            ),
            "portrait only",
        ),
    ],
)
def test_check_device_family_rejects_an_archive_app_store_connect_would_refuse(
    tmp_path, capsys, info, fragment
):
    plist = _write_plist(tmp_path / "Info.plist", info)
    code, out, err = run(["check-device-family", str(plist)], {}, capsys)
    assert code == 1
    assert out == ""
    assert any(line.startswith("error:") and fragment in line for line in err.splitlines()), err


def test_check_device_family_fails_on_a_missing_or_unreadable_file(tmp_path, capsys):
    code, _out, err = run(["check-device-family", str(tmp_path / "missing.plist")], {}, capsys)
    assert code == 1
    assert "error:" in err
    junk = tmp_path / "junk.plist"
    junk.write_bytes(b"not a property list")
    code, _out, err = run(["check-device-family", str(junk)], {}, capsys)
    assert code == 1
    assert "error:" in err


def test_workflow_requires_ipad_support_before_export(workflow):
    steps = workflow["jobs"]["testflight"]["steps"]
    names = [st["name"] for st in steps]
    check = names.index("Check device family")
    assert names.index("Archive") < check < names.index("Export (and upload unless dry run)")
    script = steps[check]["run"]
    assert "scripts/ios_testflight.py check-device-family" in script
    assert "VoxQuieta.app/Info.plist" in script


def test_whats_new_notes_are_generated_before_the_project(workflow):
    """BITB-444: the bundled What's New file is regenerated before XcodeGen picks up resources."""
    steps = _steps(workflow)
    names = [s["name"] for s in steps]
    assert "Generate What's New notes" in names
    generate = steps[names.index("Generate What's New notes")]
    assert generate["run"].strip() == "python3 scripts/generate_ios_whats_new.py"
    assert names.index("Generate What's New notes") < names.index("Generate Xcode project")


def test_ios_ci_and_makefile_generate_whats_new_before_xcodegen():
    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "ios-ci.yml").read_text())
    steps = ci["jobs"]["app-tests"]["steps"]
    names = [s["name"] for s in steps]
    assert names.index("Generate What's New notes") < names.index("Generate Xcode project")
    for trigger in ("pull_request", "push"):
        paths = ci.get("on", ci.get(True))[trigger]["paths"]  # PyYAML reads the key `on` as True
        for needed in (
            "scripts/generate_ios_whats_new.py",
            "release-notes/**",
            ".release-please-manifest.json",
        ):
            assert needed in paths
    make = (ROOT / "Makefile").read_text()
    target = make[make.index("ios-app-test:") :]
    assert target.index("generate_ios_whats_new.py") < target.index("xcodegen generate")


# ------------------------------------------------ release tags and app version (BITB-088)

MANIFEST = ROOT / ".release-please-manifest.json"


def write_manifest(tmp_path, version="1.64.0"):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({".": version}))
    return path


@pytest.mark.parametrize("version", ["1.64.0", "2.0.10", "10.20.30"])
def test_check_tag_accepts_a_matching_tag(version, tmp_path, capsys):
    path = write_manifest(tmp_path, version)
    code, out, _ = run(
        ["check-tag", "--manifest", str(path)], {"GITHUB_REF_NAME": f"v{version}"}, capsys
    )
    assert code == 0 and f"v{version}" in out


@pytest.mark.parametrize(
    "tag", ["v1.64.1", "v1.65.0", "v2.64.0", "1.64.0", "v1.64", "v1.64.0-rc1", "vx", ""]
)
def test_check_tag_refuses_a_tag_that_differs_or_is_malformed(tag, tmp_path, capsys):
    path = write_manifest(tmp_path)
    code, out, err = run(["check-tag", "--manifest", str(path)], {"GITHUB_REF_NAME": tag}, capsys)
    assert code == 1 and out == "" and "error" in err


@pytest.mark.parametrize(
    "content", ["", "not json", "[]", '{"x": "1.0.0"}', '{".": 1}', '{".": "1.64"}']
)
def test_check_tag_refuses_an_unusable_manifest(content, tmp_path, capsys):
    path = tmp_path / "manifest.json"
    path.write_text(content)
    assert (
        run(["check-tag", "--manifest", str(path)], {"GITHUB_REF_NAME": "v1.64.0"}, capsys)[0] == 1
    )


def test_check_tag_refuses_a_missing_manifest(tmp_path, capsys):
    code, _, err = run(
        ["check-tag", "--manifest", str(tmp_path / "none.json")],
        {"GITHUB_REF_NAME": "v1.0.0"},
        capsys,
    )
    assert code == 1 and "manifest" in err


def test_the_real_manifest_is_usable_for_the_app_version():
    assert mod.manifest_version(MANIFEST) == json.loads(MANIFEST.read_text())["."]


def test_marketing_version_is_the_manifest_version(tmp_path, capsys):
    path = write_manifest(tmp_path, "1.65.2")
    code, out, _ = run(["marketing-version", "--manifest", str(path)], {}, capsys)
    assert code == 0 and out.strip() == "1.65.2"


def test_marketing_version_ignores_any_switch_variable(tmp_path, capsys):
    # The old IOS_VERSION_FROM_MANIFEST switch is gone: the version always follows the manifest.
    path = write_manifest(tmp_path, "1.65.2")
    for raw in ("", "false", "true", "nonsense"):
        code, out, _ = run(
            ["marketing-version", "--manifest", str(path)],
            {"IOS_VERSION_FROM_MANIFEST": raw},
            capsys,
        )
        assert code == 0 and out.strip() == "1.65.2"


@pytest.mark.parametrize("version", ["1.64", "1.64.0-rc1", "v1.64.0", "", "1.64.0.1"])
def test_marketing_version_fails_on_a_manifest_version_apple_would_reject(
    version, tmp_path, capsys
):
    path = write_manifest(tmp_path, version)
    code, out, _ = run(["marketing-version", "--manifest", str(path)], {}, capsys)
    assert code == 1 and out == ""


def _run(path, status, conclusion=None, started="2026-12-30T10:00:00Z"):
    return {"path": path, "status": status, "conclusion": conclusion, "run_started_at": started}


IOS_CI = ".github/workflows/ios-ci.yml"


@pytest.mark.parametrize(
    "runs,expected",
    [
        ([], "missing"),
        ([_run(".github/workflows/android-ci.yml", "completed", "success")], "missing"),
        ([_run(IOS_CI, "completed", "success")], "success"),
        ([_run(IOS_CI, "completed", "failure")], "failed"),
        ([_run(IOS_CI, "completed", "cancelled")], "cancelled"),
        ([_run(IOS_CI, "completed", "skipped")], "failed"),
        ([_run(IOS_CI, "completed", "timed_out")], "failed"),
        ([_run(IOS_CI, "completed", None)], "failed"),
        ([_run(IOS_CI, "in_progress")], "pending"),
        ([_run(IOS_CI, "queued")], "pending"),
        # The newest run wins, so a re-run after a failure counts, and a later failure counts too.
        (
            [
                _run(IOS_CI, "completed", "failure", "2026-12-30T10:00:00Z"),
                _run(IOS_CI, "completed", "success", "2026-12-30T10:30:00Z"),
            ],
            "success",
        ),
        (
            [
                _run(IOS_CI, "completed", "success", "2026-12-30T10:00:00Z"),
                _run(IOS_CI, "completed", "failure", "2026-12-30T10:30:00Z"),
            ],
            "failed",
        ),
        # Other workflows' failures do not matter.
        (
            [
                _run(IOS_CI, "completed", "success"),
                _run(".github/workflows/test_update.yml", "completed", "failure"),
            ],
            "success",
        ),
    ],
)
def test_ci_verdict(runs, expected):
    assert mod.ci_verdict({"workflow_runs": runs}) == expected
    assert mod.ci_verdict(runs) == expected


def test_ci_verdict_command_reads_stdin(monkeypatch, capsys):
    import io

    payload = json.dumps({"workflow_runs": [_run(IOS_CI, "completed", "success")]})
    monkeypatch.setattr(sys, "stdin", io.StringIO(payload))
    code, out, _ = run(["ci-verdict"], {}, capsys)
    assert code == 0 and out.strip() == "success"


@pytest.mark.parametrize("stdin", ["", "nope", '{"workflow_runs": 3}', "3"])
def test_ci_verdict_command_fails_closed_on_bad_input(stdin, monkeypatch, capsys):
    import io

    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    code, out, _ = run(["ci-verdict"], {}, capsys)
    assert code == 1 and out == ""


def test_gate_job_runs_only_for_tags_and_has_read_only_permissions(workflow):
    gate = workflow["jobs"]["gate"]
    assert gate["if"] == "github.ref_type == 'tag'"
    assert gate["runs-on"] == "ubuntu-latest"
    assert gate["permissions"] == {"contents": "read", "actions": "read"}
    # The gate never sees the signing secrets or the environment.
    assert "environment" not in gate
    assert "APPSTORE" not in yaml.safe_dump(gate)
    names = [s["name"] for s in gate["steps"]]
    assert names.index("Tag matches the release manifest") < names.index(
        "Wait for iOS CI on the tagged commit"
    )


def test_upload_waits_for_the_gate_but_is_not_skipped_when_the_gate_is_skipped(workflow):
    job = workflow["jobs"]["testflight"]
    assert job["needs"] == ["gate"]
    condition = " ".join(job["if"].split())
    # !cancelled(), not always(): a job whose `if` is true under always() cannot be cancelled while it
    # runs, and this job publishes.
    assert condition.startswith("!cancelled() &&")
    assert "always()" not in condition
    assert (
        "needs.gate.result == 'success'" in condition
        and "needs.gate.result == 'skipped'" in condition
    )
    # A failed or cancelled gate matches neither, so the upload does not run.
    assert "needs.gate.result != " not in condition
    # A release tag is never skipped by [skip testflight].
    assert "github.ref_type == 'tag'" in condition


def test_gate_polls_with_a_deadline_and_fails_closed(workflow):
    text = next(
        s for s in workflow["jobs"]["gate"]["steps"] if s["name"].startswith("Wait for iOS CI")
    )["run"]
    assert "ci-verdict" in text and "exit 1" in text and "DEADLINE" in text and "GRACE" in text
    assert "${{" not in text


def test_app_version_step_feeds_archive_through_an_env_var(workflow):
    steps = _steps(workflow)
    names = [s["name"] for s in steps]
    assert names.index("Choose the app version") < names.index("Archive")
    choose = steps[names.index("Choose the app version")]
    assert "env" not in choose  # no switch: the version always comes from the manifest
    assert "ios_testflight.py marketing-version" in choose["run"]
    assert choose["id"] == "version"
    archive = steps[names.index("Archive")]
    assert archive["env"]["MARKETING_VERSION"] == "${{ steps.version.outputs.value }}"
    assert 'MARKETING_VERSION="$MARKETING_VERSION"' in archive["run"]
    assert "VERSION_ARGS" not in archive["run"]
    assert "IOS_VERSION_FROM_MANIFEST" not in WORKFLOW.read_text()


def test_the_tag_filter_only_matches_release_tags():
    pattern = _on(yaml.safe_load(WORKFLOW.read_text()))["push"]["tags"][0]
    # GitHub's filter is a glob, where + repeats the previous character class: mirror it as a regex.
    regex = re.compile(pattern)
    for tag in ("v1.64.0", "v10.2.33"):
        assert regex.fullmatch(tag)
    for tag in ("1.64.0", "v1.64", "v1.64.0-rc1", "release-1", "vx.y.z"):
        assert not regex.fullmatch(tag)


def test_exact_conditions_and_commands(workflow):
    job = workflow["jobs"]["testflight"]
    assert " ".join(job["if"].split()) == (
        "!cancelled() && (needs.gate.result == 'success' || needs.gate.result == 'skipped') && "
        "(github.event_name == 'workflow_dispatch' || github.ref_type == 'tag' || "
        "!contains(github.event.head_commit.message, '[skip testflight]'))"
    )
    check = next(
        s
        for s in workflow["jobs"]["gate"]["steps"]
        if s["name"] == "Tag matches the release manifest"
    )
    assert check["run"].strip() == "python3 scripts/ios_testflight.py check-tag"


def test_project_yml_takes_the_app_version_from_marketing_version():
    # The Archive step overrides MARKETING_VERSION; it only reaches the app through this setting.
    project = yaml.safe_load((ROOT / "ios/project.yml").read_text())
    plist = project["targets"]["VoxQuieta"]["info"]["properties"]
    assert plist["CFBundleShortVersionString"] == "$(MARKETING_VERSION)"


# ------------------------------------------------ the gate's shell, run with stubs


def _run_gate(tmp_path, responses, *, api_fails=(), env_extra=None):
    """Run the gate's wait step under bash -eo pipefail with fake gh, date and sleep.

    `responses` is a list of workflow-run lists, one per poll (the last repeats). `api_fails` is a set
    of poll numbers (1-based) on which `gh api` exits 1. Fake time starts at 1000 and `sleep 30` adds 30.
    """
    bindir = tmp_path / "bin"
    bindir.mkdir()
    state = tmp_path / "state"
    state.mkdir()
    (state / "now").write_text("1000")
    (state / "polls").write_text("0")
    (state / "responses.json").write_text(json.dumps(responses))
    (state / "fails").write_text(json.dumps(sorted(api_fails)))
    (bindir / "date").write_text(f"#!/bin/bash\ncat {state}/now\n")
    (bindir / "sleep").write_text(
        f"#!/bin/bash\necho $(( $(cat {state}/now) + $1 )) > {state}/now\n"
    )
    (bindir / "gh").write_text(f"""#!/usr/bin/env python3
import json, sys
n = int(open("{state}/polls").read()) + 1
open("{state}/polls", "w").write(str(n))
if n in json.load(open("{state}/fails")):
    # Real gh prints the error body on stdout and exits 1.
    print(json.dumps({{"message": "Server Error", "status": "502"}}))
    sys.exit(1)
responses = json.load(open("{state}/responses.json"))
print(json.dumps({{"workflow_runs": responses[min(n, len(responses)) - 1]}}))
""")
    for f in bindir.iterdir():
        f.chmod(0o755)
    wf = yaml.safe_load(WORKFLOW.read_text())
    script = next(
        s for s in wf["jobs"]["gate"]["steps"] if s["name"].startswith("Wait for iOS CI")
    )["run"]
    env = {
        "PATH": f"{bindir}:{os.environ['PATH']}",
        "GITHUB_REPOSITORY": "owner/repo",
        "GITHUB_SHA": "abc123",
        "HOME": str(tmp_path),
        **(env_extra or {}),
    }
    import subprocess

    proc = subprocess.run(
        ["bash", "-eo", "pipefail", "-c", script],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return proc, int((state / "now").read_text()) - 1000, int((state / "polls").read_text())


OK = [_run(IOS_CI, "completed", "success")]
RUNNING = [_run(IOS_CI, "in_progress")]


def test_gate_passes_on_a_green_run(tmp_path):
    proc, elapsed, polls = _run_gate(tmp_path, [OK])
    assert proc.returncode == 0 and elapsed == 0 and polls == 1


@pytest.mark.parametrize(
    "conclusion,word", [("failure", "did not succeed"), ("cancelled", "cancelled")]
)
def test_gate_refuses_a_red_or_cancelled_run_at_once(tmp_path, conclusion, word):
    proc, elapsed, _ = _run_gate(tmp_path, [[_run(IOS_CI, "completed", conclusion)]])
    assert proc.returncode == 1 and elapsed == 0 and word in proc.stderr


def test_gate_waits_while_pending_then_passes(tmp_path):
    proc, elapsed, polls = _run_gate(tmp_path, [RUNNING, RUNNING, OK])
    assert proc.returncode == 0 and elapsed == 60 and polls == 3


def test_gate_gives_up_after_the_deadline_while_pending(tmp_path):
    proc, elapsed, _ = _run_gate(tmp_path, [RUNNING])
    assert proc.returncode == 1 and 2700 <= elapsed < 2800 and "45 minutes" in proc.stderr


def test_gate_waits_ten_minutes_for_a_missing_run_then_fails(tmp_path):
    proc, elapsed, _ = _run_gate(tmp_path, [[]])
    assert proc.returncode == 1 and 600 <= elapsed < 700 and "no iOS CI run" in proc.stderr


def test_gate_accepts_a_run_that_appears_during_the_grace(tmp_path):
    proc, elapsed, _ = _run_gate(tmp_path, [[], [], RUNNING, OK])
    assert proc.returncode == 0 and elapsed == 90


def test_gate_survives_a_transient_api_error(tmp_path):
    proc, elapsed, polls = _run_gate(tmp_path, [OK], api_fails={1, 2})
    assert proc.returncode == 0 and polls == 3 and elapsed == 60


def test_gate_survives_an_api_error_after_the_grace_while_ci_is_still_running(tmp_path):
    # Poll 25 is at 720 s, past the 10 minute grace. An error there must not read as "no CI run".
    proc, _, _ = _run_gate(tmp_path, [RUNNING] * 30 + [OK], api_fails={25})
    assert proc.returncode == 0, proc.stderr


def test_a_persistently_failing_api_never_passes_the_gate(tmp_path):
    proc, elapsed, _ = _run_gate(tmp_path, [OK], api_fails=set(range(1, 200)))
    assert proc.returncode == 1 and 2700 <= elapsed < 2800 and "45 minutes" in proc.stderr


def test_gate_and_build_number_wiring(workflow):
    gate = workflow["jobs"]["gate"]
    assert all("continue-on-error" not in step for step in gate["steps"])
    assert "continue-on-error" not in gate
    wait = next(s for s in gate["steps"] if s["name"].startswith("Wait for iOS CI"))["run"]
    assert "head_sha=${GITHUB_SHA}" in wait
    number = next(s for s in _steps(workflow) if s["name"] == "Compute build number")
    assert 'NUMBER="$(python3 scripts/ios_testflight.py build-number)"' in number["run"]
    assert "GITHUB_RUN" not in number["run"]
    project = yaml.safe_load((ROOT / "ios/project.yml").read_text())
    plist = project["targets"]["VoxQuieta"]["info"]["properties"]
    assert plist["CFBundleVersion"] == "$(CURRENT_PROJECT_VERSION)"


# ------------------------------------------------ what to submit for review (BITB-574)


def test_submit_summary_names_the_build_and_shows_the_text(tmp_path, capsys):
    (tmp_path / "1.66.0").mkdir()
    (tmp_path / "1.66.0" / "app-store.txt").write_text("- Smoother chats.\n", encoding="utf-8")
    argv = ["submit-summary", "--version", "1.66.0", "--build", "1798841170"]
    code, out, _ = run([*argv, "--notes-dir", str(tmp_path)], {}, capsys)
    assert code == 0
    assert "**1.66.0**" in out and "**1798841170**" in out
    assert "```text\n- Smoother chats.\n```" in out
    assert "Submit for Review" in out


def test_submit_summary_says_when_the_text_is_missing(tmp_path, capsys):
    argv = ["submit-summary", "--version", "1.66.0", "--build", "1", "--notes-dir", str(tmp_path)]
    code, out, _ = run(argv, {}, capsys)
    assert code == 0  # the build is already uploaded: say it, do not fail the run
    assert "1.66.0/app-store.txt` does not exist" in out and "```" not in out


def test_submit_summary_step_runs_after_the_upload_on_tags_only(workflow):
    steps = _steps(workflow)
    names = [s["name"] for s in steps]
    step = steps[names.index("Show what to submit")]
    assert names.index("Export (and upload unless dry run)") < names.index("Show what to submit")
    assert step["if"] == "github.ref_type == 'tag'"
    assert step["env"] == {
        "BUILD_NUMBER": "${{ steps.build.outputs.number }}",
        "APP_VERSION": "${{ steps.version.outputs.value }}",
    }
    assert "submit-summary" in step["run"] and '>> "$GITHUB_STEP_SUMMARY"' in step["run"]
