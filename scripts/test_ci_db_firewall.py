"""Offline tests for scripts/ci_db_firewall.sh and the gha-* rule sweep (BITB-468).

Fake `az`, `curl`, `sleep` and `timeout` executables are put first on PATH, so no cloud, network or
waiting is involved. The fake `timeout` stands in for the script's TCP probe.
"""

import json
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "ci_db_firewall.sh"
CLEANUP = ROOT / ".github" / "workflows" / "db-firewall-cleanup.yml"

HOST = "example-db.postgres.database.azure.com"
IP = "203.0.113.7"
CREATE = ["postgres", "flexible-server", "firewall-rule", "create"]
DELETE = ["postgres", "flexible-server", "firewall-rule", "delete"]
LIST = ["postgres", "flexible-server", "firewall-rule", "list"]

# Every fake appends its argv to <state>/<name>.log.
PRELUDE = f"""#!{sys.executable}
import json, os, sys
state = os.environ["FAKE_STATE"]
args = sys.argv[1:]
def log(name):
    with open(os.path.join(state, name + ".log"), "a") as f:
        f.write(json.dumps(args) + "\\n")
def calls(name):
    path = os.path.join(state, name + ".log")
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(line) for line in f]
"""

FAKE_AZ = """
log("az")
verb = args[3]
if verb == "list":
    print(os.environ.get("FAKE_RULES", ""))
    sys.exit(0)
nth = sum(1 for c in calls("az") if c[3] == verb)
if nth <= int(os.environ.get("FAKE_" + verb.upper() + "_FAILS", "0")):
    print("ERROR: fake az failure", file=sys.stderr)
    sys.exit(1)
if verb == "create":
    open(os.path.join(state, "rule-created"), "w").close()
"""

FAKE_CURL = """
log("curl")
replies = json.loads(os.environ["FAKE_CURL_REPLIES"])
sys.stdout.write(replies.get(args[-1], ""))
"""

# FAKE_PROBE: "open" = always reachable, "rule" = reachable once a rule exists, "closed" = never.
FAKE_TIMEOUT = """
log("timeout")
mode = os.environ["FAKE_PROBE"]
ok = mode == "open" or (mode == "rule" and os.path.exists(os.path.join(state, "rule-created")))
sys.exit(0 if ok else 124)
"""

FAKE_SLEEP = """
log("sleep")
"""


class Runner:
    def __init__(self, tmp_path: Path):
        self.state = tmp_path / "state"
        self.temp = tmp_path / "runner-temp"
        self.bin = tmp_path / "bin"
        for directory in (self.state, self.temp, self.bin):
            directory.mkdir()
        fakes = {"az": FAKE_AZ, "curl": FAKE_CURL, "timeout": FAKE_TIMEOUT, "sleep": FAKE_SLEEP}
        for name, body in fakes.items():
            path = self.bin / name
            path.write_text(PRELUDE + body)
            path.chmod(path.stat().st_mode | stat.S_IEXEC)

    @property
    def rule_file(self) -> Path:
        return self.temp / "db-firewall-rule"

    def env(self, **extra) -> dict:
        env = {k: v for k, v in os.environ.items() if k != "RULE_SUFFIX"}
        env.update(
            PATH=f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            FAKE_STATE=str(self.state),
            FAKE_PROBE="rule",
            FAKE_CURL_REPLIES=json.dumps({"https://api.ipify.org": IP}),
            DB_HOST=HOST,
            RESOURCE_GROUP="example-rg",
            RUNNER_TEMP=str(self.temp),
            GITHUB_RUN_ID="123456789",
            GITHUB_RUN_ATTEMPT="2",
            GITHUB_JOB="run-migrations",
        )
        env.update(extra)
        return env

    def run(self, command: str, **extra) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(SCRIPT), command],
            env=self.env(**extra),
            capture_output=True,
            check=False,
            text=True,
            timeout=60,
        )

    def calls(self, name: str) -> list:
        path = self.state / f"{name}.log"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text().splitlines()]

    def calls_for(self, verb: list) -> list:
        return [c for c in self.calls("az") if c[: len(verb)] == verb]


@pytest.fixture
def runner(tmp_path):
    return Runner(tmp_path)


def _flags(call: list, verb: list) -> dict:
    rest = [a for a in call[len(verb) :] if a != "--yes"]
    return dict(zip(rest[::2], rest[1::2]))


def test_reachable_host_needs_no_rule(runner):
    result = runner.run("open", FAKE_PROBE="open")
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"reachable without a rule (egress {IP})" in result.stdout
    # The probe must target the Postgres port of the given host: a wrong one blocks every deploy.
    (probe,) = runner.calls("timeout")
    assert "/5432" in probe[3] and probe[-1] == runner.env()["DB_HOST"]
    assert runner.calls("az") == []
    assert not runner.rule_file.exists()


def test_blocked_runner_gets_exactly_one_rule(runner):
    result = runner.run("open")
    assert result.returncode == 0, result.stdout + result.stderr
    (call,) = runner.calls("az")
    name = runner.rule_file.read_text().strip()
    assert call == CREATE + [
        "--resource-group", "example-rg",
        "--server-name", "example-db",
        "--name", name,
        "--start-ip-address", IP,
        "--end-ip-address", IP,
        "--output", "none",
    ]  # fmt: skip
    assert re.fullmatch(r"gha-\d{10}-123456789-2-run-migrations", name), name
    assert len(name) <= 128
    assert f"::notice::DB firewall: egress {IP} was blocked, reachable after rule {name}" in (
        result.stdout
    )


def test_suffix_gives_distinct_sanitised_names(tmp_path):
    names = []
    for index, suffix in enumerate(["kjv", "syn_od.al/x", "y" * 300]):
        (tmp_path / str(index)).mkdir()
        runner = Runner(tmp_path / str(index))
        result = runner.run("open", RULE_SUFFIX=suffix, GITHUB_JOB="seed-database")
        assert result.returncode == 0, result.stdout + result.stderr
        names.append(runner.rule_file.read_text().strip())
    for name in names:
        assert re.fullmatch(r"gha-\d{10}-[A-Za-z0-9-]+", name), name
        assert len(name) <= 128
    assert names[0].endswith("-seed-database-kjv")
    assert names[1].endswith("-seed-database-syn-od-al-x")
    assert len(set(names)) == 3


def test_create_is_retried_with_the_same_name(runner):
    result = runner.run("open", FAKE_CREATE_FAILS="2")
    assert result.returncode == 0, result.stdout + result.stderr
    creates = runner.calls_for(CREATE)
    assert len(creates) == 3
    assert len({_flags(c, CREATE)["--name"] for c in creates}) == 1
    assert "fake az failure" in result.stderr


def test_create_that_always_fails_stops_after_ten_attempts(runner):
    result = runner.run("open", FAKE_CREATE_FAILS="99")
    assert result.returncode == 1
    assert len(runner.calls_for(CREATE)) == 10
    assert runner.rule_file.exists()
    assert "::error::" in result.stdout


def test_port_that_never_opens_fails_after_bounded_probes(runner):
    result = runner.run("open", FAKE_PROBE="closed")
    assert result.returncode == 1
    assert len(runner.calls("timeout")) == 32
    error = [line for line in result.stdout.splitlines() if line.startswith("::error::")]
    assert error and IP in error[0]


def test_second_address_service_is_used_when_the_first_returns_junk(runner):
    replies = {"https://api.ipify.org": "999.1.1.1", "https://ifconfig.me": "203.0.113.9"}
    result = runner.run("open", FAKE_CURL_REPLIES=json.dumps(replies))
    assert result.returncode == 0, result.stdout + result.stderr
    assert _flags(runner.calls_for(CREATE)[0], CREATE)["--start-ip-address"] == "203.0.113.9"


def test_unknown_address_while_blocked_creates_nothing(runner):
    replies = {"https://api.ipify.org": "<html>", "https://ifconfig.me": "203.0.113"}
    result = runner.run("open", FAKE_CURL_REPLIES=json.dumps(replies))
    assert result.returncode == 1
    assert "::error::" in result.stdout
    assert runner.calls_for(CREATE) == []
    assert not runner.rule_file.exists()


def test_empty_db_host_fails(runner):
    result = runner.run("open", DB_HOST="")
    assert result.returncode == 1
    assert "::error::" in result.stdout
    assert runner.calls("az") == []


def test_close_without_a_rule_does_nothing(runner):
    result = runner.run("close")
    assert result.returncode == 0
    assert runner.calls("az") == []


@pytest.mark.parametrize("extra", [{}, {"FAKE_PROBE": "closed"}, {"FAKE_CREATE_FAILS": "99"}])
def test_close_deletes_the_recorded_rule_even_after_a_failed_open(runner, extra):
    runner.run("open", **extra)
    name = runner.rule_file.read_text().strip()
    result = runner.run("close")
    assert result.returncode == 0, result.stdout + result.stderr
    assert runner.calls_for(DELETE) == [
        DELETE
        + ["--resource-group", "example-rg", "--server-name", "example-db", "--name", name, "--yes"]
    ]


def test_delete_that_always_fails_only_warns(runner):
    runner.run("open")
    result = runner.run("close", FAKE_DELETE_FAILS="99")
    assert result.returncode == 0
    assert len(runner.calls_for(DELETE)) == 5
    name = runner.rule_file.read_text().strip()
    assert any(
        line.startswith("::warning::") and name in line for line in result.stdout.splitlines()
    )


def test_cleanup_sweeps_only_stale_temporary_rules(runner, tmp_path):
    steps = yaml.safe_load(CLEANUP.read_text())["jobs"]["cleanup-stale-firewall-rules"]["steps"]
    (script,) = [s["run"] for s in steps if "run" in s]
    step_file = tmp_path / "sweep.sh"
    step_file.write_text(script)
    now = int(time.time())
    stale = f"gha-{now - 7 * 3600}-1-1-run-migrations"
    old_client = "ClientIPAddress_2020-6-19_23-36-24"
    kept = [
        f"gha-{now - 3600}-2-1-seed-database-kjv",
        "gha-x",
        "AllowAzureServices",
        "AllowClientIP",
        "bible-app-db-mb0172",
    ]
    result = subprocess.run(
        ["bash", "-e", str(step_file)],
        env=runner.env(
            FAKE_RULES="\n".join([stale, old_client, *kept]),
            PG_RESOURCE_GROUP="example-rg",
            PG_SERVER_NAME="example-db",
            MAX_AGE_DAYS="7",
        ),
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(runner.calls_for(LIST)) == 1
    assert [_flags(c, DELETE)["--name"] for c in runner.calls_for(DELETE)] == [stale, old_client]
    assert "'gha-x'" in result.stdout


def test_cleanup_continues_after_a_failed_delete(runner, tmp_path):
    steps = yaml.safe_load(CLEANUP.read_text())["jobs"]["cleanup-stale-firewall-rules"]["steps"]
    (script,) = [s["run"] for s in steps if "run" in s]
    step_file = tmp_path / "sweep.sh"
    step_file.write_text(script)
    now = int(time.time())
    stale = [f"gha-{now - 7 * 3600}-{n}-1-run-migrations" for n in (1, 2)]
    result = subprocess.run(
        ["bash", "-e", str(step_file)],
        env=runner.env(
            FAKE_RULES="\n".join(stale),
            FAKE_DELETE_FAILS="1",
            PG_RESOURCE_GROUP="example-rg",
            PG_SERVER_NAME="example-db",
            MAX_AGE_DAYS="7",
        ),
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )
    assert [_flags(c, DELETE)["--name"] for c in runner.calls_for(DELETE)] == stale
    assert result.returncode != 0
    assert "failed=1" in result.stdout
