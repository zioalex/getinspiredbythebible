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
  build-number                   print run_number * 10 + run_attempt
  destination                    map DRY_RUN (exactly "true"/"false") to export/upload
  scrub-logs DIR                 blank the key id, issuer id and team id in every file under DIR
  pick-xcode [--requested V]     print the Xcode.app to select (highest installed, or exactly V)
  write-key DIR                  decode APPSTORE_KEY_P8 into DIR/AuthKey_<KEYID>.p8 (mode 0600)
"""

from __future__ import annotations

import argparse
import base64
import binascii
import os
import plistlib
import re
import sys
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
_P8_HEADER = "-----BEGIN PRIVATE KEY-----"
_FORBIDDEN = re.compile(r"[\s\"'`\\$]")
_XCCONFIG_KEYS = (
    ("API_BASE_URL", "IOS_API_BASE_URL", True),
    ("TURNSTILE_SITE_KEY", "IOS_TURNSTILE_SITE_KEY", False),
    ("FRONTEND_URL", "IOS_FRONTEND_URL", True),
)


class ConfigError(Exception):
    """A validation failure. The message never contains a value, only names."""


def _get(env: Mapping[str, str], name: str) -> str:
    return (env.get(name) or "").strip() if name != "APPSTORE_KEY_P8" else (env.get(name) or "")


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
    for xc_name, env_name, is_url in _XCCONFIG_KEYS:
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


_XCODE_APP = re.compile(r"Xcode_(\d+(?:\.\d+)*)\.app")
_XCODE_VERSION = re.compile(r"\d+(?:\.\d+)*")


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


def build_number(env: Mapping[str, str]) -> int:
    raw_run = env.get("GITHUB_RUN_NUMBER", "")
    raw_attempt = env.get("GITHUB_RUN_ATTEMPT", "")
    if not (
        raw_run.isascii() and raw_run.isdigit() and raw_attempt.isascii() and raw_attempt.isdigit()
    ):
        raise ConfigError("GITHUB_RUN_NUMBER and GITHUB_RUN_ATTEMPT must be integers")
    run, attempt = int(raw_run), int(raw_attempt)
    if run < 1 or not 1 <= attempt <= 9:
        raise ConfigError("GITHUB_RUN_NUMBER must be >= 1 and GITHUB_RUN_ATTEMPT 1..9")
    return run * 10 + attempt


def write_key(directory: Path, env: Mapping[str, str]) -> Path:
    key_id = _get(env, "APPSTORE_KEY_ID")
    if not _TEN_ALNUM.fullmatch(key_id):
        raise ConfigError("APPSTORE_KEY_ID must be 10 uppercase letters or digits")
    text = decode_p8(_get(env, "APPSTORE_KEY_P8"))
    path = directory / f"AuthKey_{key_id}.p8"
    write_private_file(path, text.encode("utf-8"))
    return path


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
    print(build_number(env))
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


_COMMANDS = {
    "check-env": _cmd_check_env,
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
    args = parser.parse_args(argv)

    try:
        return _COMMANDS[args.command](args, env)
    except ConfigError as exc:
        problems.append(str(exc))
    for xc_name, env_name, is_url in _XCCONFIG_KEYS:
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


_XCODE_APP = re.compile(r"Xcode_(\d+(?:\.\d+)*)\.app")
_XCODE_VERSION = re.compile(r"\d+(?:\.\d+)*")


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


def build_number(env: Mapping[str, str]) -> int:
    raw_run = env.get("GITHUB_RUN_NUMBER", "")
    raw_attempt = env.get("GITHUB_RUN_ATTEMPT", "")
    if not (
        raw_run.isascii() and raw_run.isdigit() and raw_attempt.isascii() and raw_attempt.isdigit()
    ):
        raise ConfigError("GITHUB_RUN_NUMBER and GITHUB_RUN_ATTEMPT must be integers")
    run, attempt = int(raw_run), int(raw_attempt)
    if run < 1 or not 1 <= attempt <= 9:
        raise ConfigError("GITHUB_RUN_NUMBER must be >= 1 and GITHUB_RUN_ATTEMPT 1..9")
    return run * 10 + attempt


def write_key(directory: Path, env: Mapping[str, str]) -> Path:
    key_id = _get(env, "APPSTORE_KEY_ID")
    if not _TEN_ALNUM.fullmatch(key_id):
        raise ConfigError("APPSTORE_KEY_ID must be 10 uppercase letters or digits")
    text = decode_p8(_get(env, "APPSTORE_KEY_P8"))
    path = directory / f"AuthKey_{key_id}.p8"
    write_private_file(path, text.encode("utf-8"))
    return path


def main(argv: list[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    env = os.environ if env is None else env
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check-env")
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
    args = parser.parse_args(argv)

    try:
        if args.command == "check-env":
            problems = check_env(env)
            if problems:
                for line in problems:
                    print(f"error: {line}", file=sys.stderr)
                return 1
            print("ok: all required secrets and variables are present and well formed")
        elif args.command == "write-xcconfig":
            write_private_file(args.path, render_xcconfig(env).encode("utf-8"))
            print(f"wrote {args.path}")
        elif args.command == "export-options":
            write_private_file(
                args.path, export_options(_get(env, "APPLE_TEAM_ID"), args.destination)
            )
            print(f"wrote {args.path}")
        elif args.command == "build-number":
            print(build_number(env))
        elif args.command == "destination":
            print(destination_for(env))
        elif args.command == "pick-xcode":
            print(pick_xcode(args.root, args.requested))
        elif args.command == "scrub-logs":
            failed = scrub_logs(args.directory, env)
            if failed:
                print(f"error: {failed} log file(s) could not be scrubbed", file=sys.stderr)
                return 1
            print("ok: logs scrubbed")
        elif args.command == "write-key":
            print(write_key(args.directory, env))
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
