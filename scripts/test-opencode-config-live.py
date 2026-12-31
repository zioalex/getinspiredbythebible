#!/usr/bin/env python3
"""Live-load gate for the committed opencode config (BITB-280, BITB-567).

Unit tests cannot see whether the real opencode accepts opencode.json and the
plugins: on 2026-11-08 a plugin with 26 green tests was dead on arrival. This
gate boots a scratch server of the opencode version the OpenShell sandbox runs
(ARG OPENCODE_VERSION in k8s/openshell/image/Dockerfile) in this checkout and
fails when opencode does not load a plugin, skips a config value, or misses an
agent. It needs no provider key and calls no model. Stdlib only.

opencode 2.6.7 behaviors it depends on (seen on the real binary, BITB-567):

* A bare `serve` loads nothing. The first request for a directory (here
  `plugin list`) starts loading its config, plugins and agents.
* `plugin list` fills up as plugins load, npm installs last, so the gate waits
  for every plugin it expects. One that could not be loaded is listed with "-"
  as its id; one whose setup() throws keeps its id. Both are logged as
  "failed to load plugin".
* A config value it cannot read is skipped and logged as "configuration
  normalization diagnostic"; everything else keeps working.

Usage:
  scripts/test-opencode-config-live.py                  # the gate
  scripts/test-opencode-config-live.py --self-test      # prove the gate itself
  scripts/test-opencode-config-live.py --print-version  # version under test
  scripts/test-opencode-config-live.py --keep           # keep the scratch dirs

Scratch dirs live under /tmp/opencode/, with their own HOME and XDG_*, and are
removed on success.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
AGENTS_DIR = REPO_ROOT / ".opencode" / "agents"
PLUGIN_DIR = REPO_ROOT / ".opencode" / "plugin"
PLUGIN_LIB_DIR = REPO_ROOT / ".opencode" / "lib"
DOCKERFILE = REPO_ROOT / "k8s" / "openshell" / "image" / "Dockerfile"

BOOT_TIMEOUT_S = 120  # server start plus loading, npm download included
COMMAND_TIMEOUT_S = 30
STATIC_TIMEOUT_S = 300  # make verify-opencode-config / node suite
POLL_S = 0.5
GRACE_S = 2  # lets a failing setup() and the last log lines reach the log
LOG_TAIL_LINES = 20

EXIT_PASS = 0
EXIT_FAIL = 1


class GateError(Exception):
    pass


def log(msg: str) -> None:
    print(msg, flush=True)


def sandbox_version() -> str:
    match = re.search(r"^ARG OPENCODE_VERSION=(\S+)$", DOCKERFILE.read_text(), re.MULTILINE)
    if not match:
        raise GateError(f"no ARG OPENCODE_VERSION in {DOCKERFILE}")
    return match.group(1)


def resolve_binary() -> str:
    """OPENCODE_BINARY, else `opencode` on PATH."""
    override = os.environ.get("OPENCODE_BINARY")
    if override and not pathlib.Path(override).exists():
        raise GateError(f"OPENCODE_BINARY={override} does not exist")
    binary = override or shutil.which("opencode")
    if not binary:
        raise GateError("no opencode binary: set OPENCODE_BINARY or put it on PATH")
    return binary


def check_version(binary: str) -> None:
    out = subprocess.run(
        [binary, "--version"], capture_output=True, text=True, timeout=60, check=False
    ).stdout.strip()
    expected = sandbox_version()
    if out.split()[-1:] not in ([expected], [f"v{expected}"]):
        raise GateError(
            f"opencode is {out!r}, but the sandbox image runs {expected}. Install it "
            f"with: npm install -g @opencode/cli@{expected}"
        )


# ------------------------------------------------------------------ the boot


def make_scratch(phase: str) -> pathlib.Path:
    scratch = pathlib.Path("/tmp/opencode") / (  # nosec B108 - disposable, never reused
        f"live-gate-{phase}-{os.getpid()}-{secrets.token_hex(4)}"
    )
    for sub in ("home", "xdg/config/opencode", "xdg/data", "xdg/state", "xdg/cache"):
        (scratch / sub).mkdir(parents=True)
    return scratch


def scratch_env(scratch: pathlib.Path) -> dict:
    """An isolated environment: no provider keys, no user or pod opencode settings."""
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("OPENCODE_", "OPENROUTER_"))
    }
    env["HOME"] = str(scratch / "home")
    for name in ("config", "data", "state", "cache"):
        env[f"XDG_{name.upper()}_HOME"] = str(scratch / "xdg" / name)
    env["OPENCODE_PASSWORD"] = secrets.token_hex(16)  # serve and its clients share it
    return env


def read_log(scratch: pathlib.Path) -> str:
    path = scratch / "xdg" / "data" / "opencode" / "log" / "opencode.log"
    return path.read_text(errors="replace") if path.exists() else ""


# What is booting right now, for the report of a killed gate (BITB-427).
CURRENT_BOOT: dict = {}


def boot_report(phase: str, elapsed_s: float, log_text: str) -> str:
    lines = log_text.splitlines()[-LOG_TAIL_LINES:] or ["(the boot log is empty)"]
    return "\n".join(
        [f"phase={phase} elapsed={elapsed_s:.0f}s, end of the boot log:"]
        + [f"      | {line}" for line in lines]
    )


def on_kill(signum, _frame) -> None:
    """Say where the gate was, stop the scratch opencode (it has its own session,
    so it would outlive the gate) and exit with the usual 128+signal code."""
    name = signal.Signals(signum).name
    if CURRENT_BOOT:
        report = boot_report(
            CURRENT_BOOT["phase"],
            time.time() - CURRENT_BOOT["started"],
            read_log(CURRENT_BOOT["scratch"]),
        )
        log(f"\nGATE KILLED by {name}: {report}")
        try:
            os.killpg(CURRENT_BOOT["pid"], signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    else:
        log(f"\nGATE KILLED by {name}: no scratch opencode was booting")
    os._exit(128 + signum)


def _kill_process_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            proc.kill()
        proc.wait(timeout=10)


def ask(binary: str, env: dict, url: str, *command: str) -> str:
    """Output of a client command against the scratch server; "" when it failed."""
    try:
        proc = subprocess.run(
            [binary, *command, "--server", url],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return ""
    return proc.stdout if proc.returncode == 0 else ""


def parse_plugin_list(text: str) -> dict:
    """`plugin list` output as {source: id}. Empty while plugins still load."""
    rows = [line.split(None, 2) for line in text.splitlines()]
    if ["ID", "VERSION", "SOURCE"] not in rows:
        return {}
    rows = rows[rows.index(["ID", "VERSION", "SOURCE"]) + 1 :]
    return {row[2].strip(): row[0] for row in rows if len(row) == 3}


def boot(
    binary: str, env: dict, scratch: pathlib.Path, phase: str, plugins: list
) -> dict | None:
    """Boot a server on this checkout. Returns what it loaded once every source in
    `plugins` is listed, failed or not; None when that never happens."""
    output = scratch / "serve.out"
    with output.open("w") as sink:
        proc = subprocess.Popen(
            [binary, "serve", "--port", "0"],
            cwd=str(REPO_ROOT),
            env=env,
            stdout=sink,
            stderr=subprocess.STDOUT,
            start_new_session=True,  # its own process group, for the kill
        )
    CURRENT_BOOT.update(phase=phase, started=time.time(), scratch=scratch, pid=proc.pid)
    deadline = time.time() + BOOT_TIMEOUT_S
    try:
        while time.time() < deadline and proc.poll() is None:
            url = re.search(r"listening on (http://\S+)", output.read_text())
            listed = url and parse_plugin_list(
                ask(binary, env, url[1], "plugin", "list")
            )
            if listed and set(plugins) <= set(listed):
                agents = json.loads(ask(binary, env, url[1], "debug", "agents") or "[]")
                time.sleep(GRACE_S)
                return {
                    "plugins": listed,
                    "agents": {agent["id"] for agent in agents},
                    "log": read_log(scratch),
                }
            time.sleep(POLL_S)
        return None
    finally:
        _kill_process_group(proc)
        CURRENT_BOOT.clear()


def boot_with_retry(
    binary: str, phase: str, scratches: list, plugins: list, prepare=None
) -> dict:
    """boot(), retried once in a fresh scratch: a killed boot leaves state behind."""
    for attempt in (1, 2):
        scratch = make_scratch(phase)
        scratches.append(scratch)
        if prepare:
            prepare(scratch)
        started = time.time()
        loaded = boot(binary, scratch_env(scratch), scratch, phase, plugins)
        elapsed = time.time() - started
        if loaded:
            log(f"      {phase}: scratch opencode loaded in {elapsed:.0f}s")
            return loaded
        text = (scratch / "serve.out").read_text() + read_log(scratch)
        text = re.sub(r"server password \S+", "server password (hidden)", text)
        log(
            f"[WARN] {phase}: scratch boot {attempt} of 2 did not finish loading; "
            + boot_report(phase, elapsed, text)
        )
    raise GateError(f"{phase}: the scratch opencode never finished loading")


# ------------------------------------------------------------ what went wrong


def expected_plugins(config: dict) -> list:
    """Sources opencode must list: the config's entries and .opencode/plugin/ files."""
    entries = [e if isinstance(e, str) else e[0] for e in config.get("plugin") or []]
    listed = [entry.removeprefix("file://") for entry in entries]  # as opencode does
    files = [
        str(path)
        for path in sorted(PLUGIN_DIR.glob("*"))
        if path.suffix in (".ts", ".js")
    ]
    return listed + files


def logged_problems(log_text: str) -> list:
    """Plugin failures and skipped config values, each once."""
    problems = []
    for line in log_text.splitlines():
        for message, fields in (
            ("failed to load plugin", ("target", "plugin.id", "cause")),
            ("configuration normalization diagnostic", ("source", "path", "action")),
        ):
            if f'message="{message}"' not in line:
                continue
            found = [
                f"{name}={match[1]}"
                for name in fields
                if (match := re.search(rf' {name}=("(?:[^"\\]|\\.)*"|\S+)', line))
            ]
            problems.append(f"{message}: {' '.join(found)}")
    return list(dict.fromkeys(problems))


def find_problems(loaded: dict, plugins: list, agents: set) -> list:
    problems = logged_problems(loaded["log"])
    for source in plugins:
        if loaded["plugins"].get(source, "-") == "-":
            problems.append(f"plugin not loaded: {source}")
    problems += [
        f"agent missing at runtime: {a}" for a in sorted(agents - loaded["agents"])
    ]
    return problems


# ---------------------------------------------------------------- normal mode


def static_assertions(results: list) -> None:
    """Assertions against the COMMITTED config file itself."""
    committed = REPO_ROOT / "opencode.json"
    log("")
    log("[1/5] committed opencode.json parses as valid JSON")
    try:
        config = json.loads(committed.read_text())
    except (ValueError, OSError) as exc:
        raise GateError(f"opencode.json is not valid JSON: {exc}")
    results.append(True)

    log("[2/5] expected agent roster present (.opencode/agents/*.md ⊆ config)")
    md_agents = sorted(p.stem for p in AGENTS_DIR.glob("*.md"))
    if not md_agents:
        raise GateError("no .opencode/agents/*.md found — nothing to gate")
    missing = [n for n in md_agents if n not in config.get("agent", {})]
    if missing:
        raise GateError(f"agents missing from generated config: {missing}")
    results.append(True)

    log(
        "[3/5] every mode:subagent agent carries permission.question=deny "
        "(asserted for those that DECLARE the question permission)"
    )
    subagents = [
        (n, s)
        for n, s in config.get("agent", {}).items()
        if s.get("mode") == "subagent"
    ]
    declared = blocked = 0
    for name, spec in subagents:
        perm = spec.get("permission")
        if not isinstance(perm, dict):
            continue
        if "question" in perm:
            declared += 1
            if perm["question"] != "deny":
                raise GateError(
                    f"{name}: permission.question is {perm['question']!r}, "
                    "expected 'deny' (subagents must never be able to park a "
                    "session on a question)"
                )
        else:
            blocked += 1
            log(
                f"      [WARN] {name}: carries a permission block without a "
                "question key — its sessions can still ask questions "
                "(deadlock risk until BITB-269/PR #1254 adds question:deny "
                "to every subagent)"
            )
    log(
        f"      {declared} subagent agent(s) declare question permission "
        f"(all assert deny); {blocked} carry a permission block without the "
        f"question key; {len(subagents) - declared - blocked} carry no "
        "permission block at all"
    )
    results.append(True)


def tooling_assertions(results: list) -> None:
    log("[4/5] make verify-opencode-config and the node plugin suite pass")
    proc = subprocess.run(
        ["make", "verify-opencode-config"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=STATIC_TIMEOUT_S,
        check=False,
    )
    if proc.returncode != 0:
        tail = "\n".join((proc.stdout + proc.stderr).splitlines()[-10:])
        raise GateError(f"make verify-opencode-config failed:\n{tail}")
    results.append(True)

    tests = sorted(PLUGIN_LIB_DIR.glob("*.test.ts")) if PLUGIN_LIB_DIR.exists() else []
    if not tests:
        log("      SKIP: no .opencode/lib/*.test.ts present")
    else:
        if shutil.which("node") is None:
            raise GateError(
                "plugin tests exist but node is not on PATH — the suite cannot run"
            )
        proc = subprocess.run(
            ["node", "--experimental-strip-types", "--test", *[str(t) for t in tests]],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=STATIC_TIMEOUT_S,
            check=False,
        )
        if proc.returncode != 0:
            tail = "\n".join((proc.stdout + proc.stderr).splitlines()[-10:])
            raise GateError(f"node plugin suite failed:\n{tail}")
        for line in proc.stdout.splitlines():
            if line.startswith(("# tests", "# pass", "# fail")):
                log(f"      {line}")
        results.append(True)


def live_load_check(binary: str, results: list, scratches: list) -> None:
    log("[5/5] scratch boot: every plugin and agent loads, no config value is skipped")
    config = json.loads((REPO_ROOT / "opencode.json").read_text())
    plugins = expected_plugins(config)
    if not plugins:
        raise GateError("no plugins expected: nothing would prove the boot finished")
    agents = {name for name, a in config["agent"].items() if not a.get("disable")}
    loaded = boot_with_retry(binary, "load-check", scratches, plugins)
    problems = find_problems(loaded, plugins, agents)
    for problem in problems:
        log(f"      [FAIL] {problem}")
    if problems:
        raise GateError(
            f"{len(problems)} problem(s) in the real opencode (scratch: {scratches[-1]})"
        )
    log(f"      {len(plugins)} plugin(s) and {len(agents)} agent(s) loaded")
    results.append(True)


def normal_mode(binary: str, scratches: list) -> None:
    results: list = []
    check_version(binary)
    static_assertions(results)
    tooling_assertions(results)
    live_load_check(binary, results, scratches)
    log(f"\nGATE PASSED: {len(results)} assertion group(s) green")


# --------------------------------------------------------------- self-test


def self_test(binary: str, scratches: list) -> None:
    """Boot with known defects next to the committed config; each must be caught."""
    check_version(binary)

    def inject(scratch: pathlib.Path) -> None:
        user_config = scratch / "xdg" / "config" / "opencode"
        (user_config / "plugin").mkdir()
        # The 2026-11-08 defect: a module shape the loader rejects.
        (user_config / "plugin" / "canary-shape.ts").write_text(
            "export default async () => ({});\nexport const CANARY = 'x';\n"
        )
        (user_config / "plugin" / "canary-setup.ts").write_text(
            "export default { id: 'canary-setup',"
            " setup() { throw new Error('canary') } };\n"
        )
        (user_config / "opencode.json").write_text(
            '{"provider": {"canary-provider": {"options": {"chunkTimeout": false}}}}'
        )

    config = json.loads((REPO_ROOT / "opencode.json").read_text())
    loaded = boot_with_retry(
        binary, "self-test", scratches, expected_plugins(config), inject
    )
    problems = find_problems(loaded, ["canary-not-listed"], {"canary-agent"})
    missed = [
        canary
        for canary in (
            "canary-shape.ts",
            "plugin.id=canary-setup",
            "$.provider.canary-provider",
            "plugin not loaded: canary-not-listed",
            "agent missing at runtime: canary-agent",
        )
        if not any(canary in problem for problem in problems)
    ]
    for problem in problems:
        log(f"      caught: {problem}")
    if missed:
        raise GateError(f"the gate is blind to: {', '.join(missed)}")
    log("\nSELF-TEST PASSED: every injected defect was caught")


def main() -> int:
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, on_kill)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--print-version", action="store_true")
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()

    if args.print_version:
        print(sandbox_version())
        return EXIT_PASS
    scratches: list = []
    (self_test if args.self_test else normal_mode)(resolve_binary(), scratches)
    for scratch in scratches:
        if args.keep:
            log(f"[--keep] scratch kept at {scratch}")
        else:
            shutil.rmtree(scratch, ignore_errors=True)
    return EXIT_PASS


if __name__ == "__main__":
    try:
        sys.exit(main())
    except GateError as exc:
        log(f"\nGATE FAILED: {exc}")
        sys.exit(EXIT_FAIL)
