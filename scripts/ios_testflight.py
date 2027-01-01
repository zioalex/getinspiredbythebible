#!/usr/bin/env python3
"""Helpers for the iOS TestFlight workflow (BITB-087 slice 4).

Stdlib only. Used by ``.github/workflows/ios-testflight.yml`` and unit-tested by
``scripts/test_ios_testflight.py``. Every subcommand fails closed and never prints a secret or
configuration value: messages name the variable, not its content.

Subcommands:
  check-env                      verify the required secrets/variables exist and look right
  write-xcconfig PATH            write ios/Config/Local.xcconfig from the IOS_* variables
  export-options PATH --destination upload|export
                                 write the ExportOptions plist for ``xcodebuild -exportArchive``
  build-number                   print the current Unix time as the build number (BITB-088)
  destination                    map DRY_RUN (exactly "true"/"false") to export/upload
  scrub-logs DIR                 blank the key id, issuer id and team id in every file under DIR
  pick-xcode [--requested V]     print the Xcode.app to select (highest installed, or exactly V)
  check-device-family PLIST      verify the archived Info.plist declares iPhone and iPad with the four
                                 iPad orientations, portrait-only iPhone and no full-screen requirement
  write-key DIR                  decode APPSTORE_KEY_P8 into DIR/AuthKey_<KEYID>.p8 (mode 0600)
  marketing-version [--manifest PATH]
                                 print the app version, the release manifest's X.Y.Z (BITB-088)
  check-tag [--manifest PATH]    verify GITHUB_REF_NAME is vX.Y.Z and equals the release manifest
                                 version (BITB-088)
  ci-verdict                     read the GitHub workflow-runs JSON for one commit on stdin and print
                                 success, pending, cancelled, failed or missing for the iOS CI workflow (BITB-088)
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import os
import plistlib
import re
import sys
import time
from collections.abc import Mapping
from pathlib import Path

REQUIRED_NAMES = (
    "APPSTORE_ISSUER_ID",
    "APPSTORE_KEY_ID",
    "APPSTORE_KEY_P8",
    "APPLE_TEAM_ID",
    "IOS_API_BASE_URL",
    "IOS_TURNSTILE_SITE_KEY",
    "IOS_FRONTEND_URL",
)

_TEN_ALNUM = re.compile(r"[A-Z0-9]{10}")
_UUID = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}")
# Split so the detect-private-key hook does not flag this source file as containing a key.
_P8_HEADER = "-----BEGIN " + "PRIVATE KEY-----"
_FORBIDDEN = re.compile(r"[\s\"'`\\$]")
_XCCONFIG_KEYS = (
    ("API_BASE_URL", "IOS_API_BASE_URL", True),
    ("TURNSTILE_SITE_KEY", "IOS_TURNSTILE_SITE_KEY", False),
    ("FRONTEND_URL", "IOS_FRONTEND_URL", True),
)


class ConfigError(Exception):
    """A validation failure. The message never contains a value, only names."""


_UNSTRIPPED = ("APPSTORE_KEY_P8", "APPSTORE_KEY_ID", "APPSTORE_ISSUER_ID", "APPLE_TEAM_ID")


def _get(env: Mapping[str, str], name: str) -> str:
    """Environment value; identifiers and the key are never stripped (whitespace is an error)."""
    value = env.get(name) or ""
    return value if name in _UNSTRIPPED else value.strip()


def decode_p8(value: str) -> str:
    """Decode the base64 p8 secret; raises ConfigError (no value in the message)."""
    try:
        text = base64.b64decode("".join(value.split()), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        raise ConfigError("APPSTORE_KEY_P8 is not valid base64 text") from None
    if _P8_HEADER not in text:
        raise ConfigError("APPSTORE_KEY_P8 does not decode to a private key")
    return text


def check_env(env: Mapping[str, str]) -> list[str]:
    """Return a list of problem messages (names only); empty means all good."""
    problems: list[str] = []
    missing = [n for n in REQUIRED_NAMES if not _get(env, n).strip()]
    if missing:
        problems.append("missing or empty: " + ", ".join(missing))
    present = {n for n in REQUIRED_NAMES if n not in missing}
    if "APPLE_TEAM_ID" in present and not _TEN_ALNUM.fullmatch(_get(env, "APPLE_TEAM_ID")):
        problems.append("APPLE_TEAM_ID must be 10 uppercase letters or digits")
    if "APPSTORE_KEY_ID" in present and not _TEN_ALNUM.fullmatch(_get(env, "APPSTORE_KEY_ID")):
        problems.append("APPSTORE_KEY_ID must be 10 uppercase letters or digits")
    if "APPSTORE_ISSUER_ID" in present and not _UUID.fullmatch(_get(env, "APPSTORE_ISSUER_ID")):
        problems.append("APPSTORE_ISSUER_ID must be a UUID")
    if "APPSTORE_KEY_P8" in present:
        try:
            decode_p8(_get(env, "APPSTORE_KEY_P8"))
        except ConfigError as exc:
            problems.append(str(exc))
    for _xc_name, env_name, is_url in _XCCONFIG_KEYS:
        if env_name in present:
            try:
                validate_value(env_name, _get(env, env_name), https_url=is_url)
            except ConfigError as exc:
                problems.append(str(exc))
    return problems


def validate_value(name: str, value: str, *, https_url: bool) -> str:
    """Validate a value destined for the xcconfig file; returns it unchanged."""
    if not value:
        raise ConfigError(f"{name} is empty")
    if _FORBIDDEN.search(value) or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ConfigError(
            f"{name} contains whitespace, a quote, a backslash, a dollar sign or a control character"
        )
    if https_url:
        if not value.startswith("https://"):
            raise ConfigError(f"{name} must start with https://")
        host = value[len("https://") :].split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
        host = host.rsplit("@", 1)[-1].split(":", 1)[0]
        if not host:
            raise ConfigError(f"{name} has an empty host")
    return value


def encode_xcconfig_value(value: str) -> str:
    """A double slash starts an xcconfig comment: split every one with the empty variable."""
    while "//" in value:  # a run of slashes needs more than one pass
        value = value.replace("//", "/$()/")
    return value


def render_xcconfig(env: Mapping[str, str]) -> str:
    lines = ["// Generated by scripts/ios_testflight.py write-xcconfig. Git-ignored; never commit."]
    for xc_name, env_name, is_url in _XCCONFIG_KEYS:
        value = validate_value(env_name, _get(env, env_name), https_url=is_url)
        lines.append(f"{xc_name} = {encode_xcconfig_value(value)}")
    return "\n".join(lines) + "\n"


def write_private_file(path: Path, data: bytes) -> None:
    """Create the file with mode 0600 regardless of the umask."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as handle:
            fd = -1
            handle.write(data)
    finally:
        if fd != -1:
            os.close(fd)


def export_options(team_id: str, destination: str) -> bytes:
    if destination not in ("upload", "export"):
        raise ConfigError("destination must be upload or export")
    if not _TEN_ALNUM.fullmatch(team_id):
        raise ConfigError("APPLE_TEAM_ID must be 10 uppercase letters or digits")
    options = {
        "method": "app-store-connect",
        "teamID": team_id,
        "signingStyle": "automatic",
        "destination": destination,
        "uploadSymbols": True,
        "manageAppVersionAndBuildNumber": False,
    }
    return plistlib.dumps(options, fmt=plistlib.FMT_XML)


def destination_for(env: Mapping[str, str]) -> str:
    """dry_run true -> export (no upload); false -> upload; anything else fails closed."""
    raw = env.get("DRY_RUN")
    if raw == "true":
        return "export"
    if raw == "false":
        return "upload"
    raise ConfigError('DRY_RUN must be exactly "true" or "false"')


def scrub_logs(directory: Path, env: Mapping[str, str]) -> int:
    """Blank the identifiers (case-insensitive) in every file below directory.

    Returns the number of files that could not be processed. A missing directory means there is
    nothing to scrub. Raises ConfigError when an identifier is not available to scrub with.
    """
    names = ("APPSTORE_KEY_ID", "APPSTORE_ISSUER_ID", "APPLE_TEAM_ID")
    secrets = [_get(env, n) for n in names]
    absent = [n for n, v in zip(names, secrets, strict=True) if not v]
    if absent:
        raise ConfigError("cannot scrub logs, missing: " + ", ".join(absent))
    pattern = re.compile(b"|".join(re.escape(v.encode("utf-8")) for v in secrets), re.IGNORECASE)
    if not directory.is_dir():
        return 0
    failures = 0
    for path in sorted(directory.rglob("*")):
        try:
            if not path.is_file():
                continue
            data = path.read_bytes()
            cleaned = pattern.sub(b"***", data)
            if cleaned != data:
                path.write_bytes(cleaned)
        except OSError:
            failures += 1
    return failures


# BITB-088: the release manifest drives the app version of release builds.
MANIFEST_PATH = Path(".release-please-manifest.json")
IOS_CI_WORKFLOW_PATH = ".github/workflows/ios-ci.yml"
_SEMVER = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+", re.ASCII)
_TAG = re.compile(r"v([0-9]+\.[0-9]+\.[0-9]+)", re.ASCII)


def manifest_version(path: Path) -> str:
    """The `.` entry of the release-please manifest, which must be X.Y.Z (what Apple accepts)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ConfigError(f"cannot read the release manifest {path}") from exc
    version = data.get(".") if isinstance(data, dict) else None
    if not isinstance(version, str) or not _SEMVER.fullmatch(version):
        raise ConfigError(f'the release manifest {path} has no X.Y.Z version under "."')
    return version


def marketing_version(manifest: Path) -> str:
    """The app version of every upload: the release manifest's version, like Android's versionName.

    Always on. A rejected 1.0.0 does not need a 1.0.0 build: rename the unreleased version in App
    Store Connect to the new number and attach the newer build.
    """
    return manifest_version(manifest)


def check_tag(manifest: Path, env: Mapping[str, str]) -> str:
    """A release tag must be vX.Y.Z and equal the manifest version (like android-publish.yml)."""
    ref = env.get("GITHUB_REF_NAME", "")
    match = _TAG.fullmatch(ref)
    if not match:
        raise ConfigError(f"the tag {ref!r} is not of the form vX.Y.Z")
    version = manifest_version(manifest)
    if version != match.group(1):
        raise ConfigError(
            f"the tag says {match.group(1)} but the release manifest says {version}: "
            "release-please's tag and manifest are out of sync, so nothing is uploaded"
        )
    return version


def ci_verdict(payload: object) -> str:
    """success | pending | cancelled | failed | missing for the newest iOS CI run in a workflow-runs response."""
    runs = payload.get("workflow_runs") if isinstance(payload, dict) else payload
    if not isinstance(runs, list):
        raise ConfigError("the workflow runs response is not a list")
    ours = [r for r in runs if isinstance(r, dict) and r.get("path") == IOS_CI_WORKFLOW_PATH]
    if not ours:
        return "missing"
    latest = max(ours, key=lambda r: str(r.get("run_started_at") or r.get("created_at") or ""))
    if latest.get("status") != "completed":
        return "pending"
    conclusion = latest.get("conclusion")
    if conclusion == "success":
        return "success"
    # A run superseded by a newer push to the same branch is cancelled, not broken: say so.
    return "cancelled" if conclusion == "cancelled" else "failed"


def submit_summary(version: str, build: str, notes_dir: Path) -> str:
    """Markdown for a release run's Summary page: the build to submit and the text to paste (BITB-574)."""
    path = notes_dir / version / "app-store.txt"
    text = path.read_text(encoding="utf-8").strip() if path.is_file() else ""
    lines = [
        f"### Submit {version} for review",
        "",
        f"1. In App Store Connect, open version **{version}** (create it if needed) and choose build "
        f"**{build}** once Apple has processed it (5 to 30 minutes).",
    ]
    if text:
        lines += [
            "2. Paste this into *What's New in This Version*:",
            "",
            "```text",
            text,
            "```",
            "",
        ]
    else:
        lines.append(
            f"2. Write *What's New in This Version* yourself: `{path.as_posix()}` does not exist. "
            "Do not name other platforms."
        )
    lines.append("3. Press *Submit for Review*.")
    return "\n".join(lines)


_XCODE_APP = re.compile(r"Xcode_([0-9]+(?:\.[0-9]+)*)\.app", re.ASCII)
_XCODE_VERSION = re.compile(r"[0-9]+(?:\.[0-9]+)*", re.ASCII)


def pick_xcode(root: Path, requested: str = "") -> Path:
    """Return the Xcode_<version>.app to select: the requested version, else the highest."""
    installed: dict[tuple[int, ...], Path] = {}
    if root.is_dir():
        for entry in root.iterdir():
            match = _XCODE_APP.fullmatch(entry.name)
            if match and entry.is_dir():
                installed[tuple(int(x) for x in match.group(1).split("."))] = entry
    if requested:
        if not _XCODE_VERSION.fullmatch(requested):
            raise ConfigError("xcode_version must contain only digits and dots")
        path = root / f"Xcode_{requested}.app"
        if not path.is_dir():
            available = ", ".join(p.name for _, p in sorted(installed.items())) or "none"
            raise ConfigError(
                f"Xcode {requested} is not installed on this runner (found: {available})"
            )
        return path
    if not installed:
        raise ConfigError("no Xcode_<version>.app found on this runner")
    return installed[max(installed)]


def build_number(now: int) -> int:
    """The build number of an upload: Unix seconds when the number is taken (BITB-088).

    App Store Connect wants every upload above the last one. run_number * 10 + attempt was fixed when
    a run started, so a release tag waiting in the gate could upload after a later push to main and
    land below it. The time is taken at upload time, rises with every upload and every re-run, and
    stays far above the old run-number builds (about 350).
    """
    if now < 1_000_000_000:
        raise ConfigError("the clock is wrong: the build number must be the current Unix time")
    return now


def write_key(directory: Path, env: Mapping[str, str]) -> Path:
    key_id = _get(env, "APPSTORE_KEY_ID")
    if not _TEN_ALNUM.fullmatch(key_id):
        raise ConfigError("APPSTORE_KEY_ID must be 10 uppercase letters or digits")
    text = decode_p8(_get(env, "APPSTORE_KEY_P8"))
    path = directory / f"AuthKey_{key_id}.p8"
    write_private_file(path, text.encode("utf-8"))
    return path


IPAD_ORIENTATIONS = (
    "UIInterfaceOrientationPortrait",
    "UIInterfaceOrientationPortraitUpsideDown",
    "UIInterfaceOrientationLandscapeLeft",
    "UIInterfaceOrientationLandscapeRight",
)


def check_device_family(info: Mapping[str, object]) -> list[str]:
    """Problems that would make App Store Connect reject the archive (BITB-428).

    The app is universal: UIDeviceFamily holds 1 (iPhone) and 2 (iPad); an iPad-capable build must
    declare all four iPad orientations and must not require full screen (that opts out of Split
    View and Slide Over). The iPhone stays portrait only.
    """
    problems: list[str] = []
    family = info.get("UIDeviceFamily")
    family_values = {str(v) for v in family} if isinstance(family, list) else set()
    for needed, name in (("1", "iPhone"), ("2", "iPad")):
        if needed not in family_values:
            problems.append(f"UIDeviceFamily does not contain {needed} ({name})")
    ipad = info.get("UISupportedInterfaceOrientations~ipad")
    ipad_values = list(ipad) if isinstance(ipad, list) else []
    missing = [o for o in IPAD_ORIENTATIONS if o not in ipad_values]
    if missing:
        problems.append("UISupportedInterfaceOrientations~ipad is missing: " + ", ".join(missing))
    if info.get("UIRequiresFullScreen") is True:
        problems.append("UIRequiresFullScreen is true (no Split View or Slide Over)")
    iphone = info.get("UISupportedInterfaceOrientations")
    if iphone != ["UIInterfaceOrientationPortrait"]:
        problems.append("UISupportedInterfaceOrientations (iPhone) is not portrait only")
    return problems


def _cmd_check_device_family(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    try:
        with args.plist.open("rb") as handle:
            info = plistlib.load(handle)
    except (OSError, plistlib.InvalidFileException, ValueError) as exc:
        print(f"error: cannot read {args.plist.name}: {exc.__class__.__name__}", file=sys.stderr)
        return 1
    if not isinstance(info, dict):
        print(f"error: {args.plist.name} is not a property list dictionary", file=sys.stderr)
        return 1
    problems = check_device_family(info)
    for line in problems:
        print(f"error: {line}", file=sys.stderr)
    if problems:
        return 1
    print("ok: the archived app declares iPhone and iPad with four iPad orientations")
    return 0


def _cmd_check_env(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    problems = check_env(env)
    for line in problems:
        print(f"error: {line}", file=sys.stderr)
    if problems:
        return 1
    print("ok: all required secrets and variables are present and well formed")
    return 0


def _cmd_write_xcconfig(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    write_private_file(args.path, render_xcconfig(env).encode("utf-8"))
    print(f"wrote {args.path}")
    return 0


def _cmd_export_options(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    write_private_file(args.path, export_options(_get(env, "APPLE_TEAM_ID"), args.destination))
    print(f"wrote {args.path}")
    return 0


def _cmd_build_number(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    print(build_number(int(time.time())))
    return 0


def _cmd_destination(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    print(destination_for(env))
    return 0


def _cmd_pick_xcode(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    print(pick_xcode(args.root, args.requested))
    return 0


def _cmd_scrub_logs(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    failed = scrub_logs(args.directory, env)
    if failed:
        print(f"error: {failed} log file(s) could not be scrubbed", file=sys.stderr)
        return 1
    print("ok: logs scrubbed")
    return 0


def _cmd_write_key(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    print(write_key(args.directory, env))
    return 0


def _cmd_marketing_version(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    print(marketing_version(args.manifest))
    return 0


def _cmd_submit_summary(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    print(submit_summary(args.version, args.build, args.notes_dir))
    return 0


def _cmd_check_tag(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    print(f"ok: tag v{check_tag(args.manifest, env)} matches the release manifest")
    return 0


def _cmd_ci_verdict(args: argparse.Namespace, env: Mapping[str, str]) -> int:
    try:
        payload = json.load(sys.stdin)
    except ValueError as exc:
        raise ConfigError("the workflow runs response is not JSON") from exc
    print(ci_verdict(payload))
    return 0


_COMMANDS = {
    "marketing-version": _cmd_marketing_version,
    "check-tag": _cmd_check_tag,
    "ci-verdict": _cmd_ci_verdict,
    "submit-summary": _cmd_submit_summary,
    "check-env": _cmd_check_env,
    "check-device-family": _cmd_check_device_family,
    "write-xcconfig": _cmd_write_xcconfig,
    "export-options": _cmd_export_options,
    "build-number": _cmd_build_number,
    "destination": _cmd_destination,
    "pick-xcode": _cmd_pick_xcode,
    "scrub-logs": _cmd_scrub_logs,
    "write-key": _cmd_write_key,
}


def main(argv: list[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    env = os.environ if env is None else env
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check-env")
    p = sub.add_parser("check-device-family")
    p.add_argument("plist", type=Path)
    p = sub.add_parser("write-xcconfig")
    p.add_argument("path", type=Path)
    p = sub.add_parser("export-options")
    p.add_argument("path", type=Path)
    p.add_argument("--destination", choices=("upload", "export"), required=True)
    sub.add_parser("build-number")
    sub.add_parser("destination")
    p = sub.add_parser("pick-xcode")
    p.add_argument("--requested", default="")
    p.add_argument("--root", type=Path, default=Path("/Applications"))
    p = sub.add_parser("scrub-logs")
    p.add_argument("directory", type=Path)
    p = sub.add_parser("write-key")
    p.add_argument("directory", type=Path)
    p = sub.add_parser("marketing-version")
    p.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    p = sub.add_parser("check-tag")
    p.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    sub.add_parser("ci-verdict")
    p = sub.add_parser("submit-summary")
    p.add_argument("--version", required=True)
    p.add_argument("--build", required=True)
    p.add_argument("--notes-dir", type=Path, default=Path("release-notes"))
    args = parser.parse_args(argv)

    try:
        return _COMMANDS[args.command](args, env)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
