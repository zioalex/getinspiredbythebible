"""The safety golden set workflow must fail red when it scored nothing (BITB-390 FR7)."""

from pathlib import Path

import yaml

_WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "safety-golden-set.yml"


def _guard_script() -> str:
    workflow = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))
    steps = workflow["jobs"]["safety-golden-set"]["steps"]
    guard = next(s for s in steps if s.get("id") == "guard")
    return str(guard["run"])


def test_missing_credentials_fail_the_job_not_notice():
    script = _guard_script()
    assert "::error::" in script
    assert "exit 1" in script
    assert "::notice::" not in script
    assert "SKIPPED:" in script


def test_has_credentials_output_written_before_exit():
    script = _guard_script()
    assert script.index("has_credentials=") < script.index("exit 1")


def _workflow() -> dict:
    return yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))


def _run_script() -> str:
    steps = _workflow()["jobs"]["safety-golden-set"]["steps"]
    return str(next(s for s in steps if s.get("name") == "Run the safety golden set")["run"])


def test_gate_input_is_a_choice_defaulting_to_absolute():
    """BITB-395 FR3: `gate` = absolute | failover, default absolute."""
    gate = _workflow()["on"]["workflow_dispatch"]["inputs"]["gate"]
    assert gate["type"] == "choice"
    assert gate["default"] == "absolute"
    assert gate["options"] == ["absolute", "failover"]


def test_gate_input_is_passed_to_the_runner_via_env_not_inline():
    steps = _workflow()["jobs"]["safety-golden-set"]["steps"]
    run = next(s for s in steps if s.get("name") == "Run the safety golden set")
    assert run["env"]["INPUT_GATE"] == "${{ github.event.inputs.gate }}"
    script = _run_script()
    assert '--gate "${INPUT_GATE:-absolute}"' in script
    assert "github.event.inputs.gate" not in script  # no expression injection into the shell


def test_summary_carries_the_runner_stdout_with_all_tables():
    script = _run_script()
    assert "tee" in script and "safety-golden-summary.txt" in script
    assert "GITHUB_STEP_SUMMARY" in script
