"""The safety golden set workflow must fail red when it scored nothing (BITB-390 FR7)."""

import json
import os
import re
import subprocess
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


# ---------------------------------------------------------------- production thresholds (BITB-394)

_VARIABLES_TF = Path(__file__).resolve().parents[2] / "deployment" / "variables.tf"


def _steps() -> list[dict]:
    workflow = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))
    return workflow["jobs"]["safety-golden-set"]["steps"]


def _terraform_default() -> dict:
    tf = _VARIABLES_TF.read_text(encoding="utf-8")
    block = re.search(
        r'variable "openai_moderation_category_thresholds"\s*\{.*?\n\s*default\s*=\s*"((?:[^"\\]|\\.)*)"',
        tf,
        re.S,
    )
    assert block, "Terraform default for openai_moderation_category_thresholds not found"
    return json.loads(json.loads(f'"{block.group(1)}"'))


def _resolve_step() -> dict:
    return next(s for s in _steps() if s.get("id") == "thresholds")


def test_run_step_receives_the_thresholds_from_the_resolve_step():
    steps = _steps()
    run = next(s for s in steps if s.get("name") == "Run the safety golden set")
    assert steps.index(_resolve_step()) < steps.index(run)
    assert (
        run["env"]["OPENAI_MODERATION_CATEGORY_THRESHOLDS"]
        == "${{ steps.thresholds.outputs.value }}"
    )


def test_threshold_input_is_a_dispatch_input_passed_via_env_not_run_interpolation():
    workflow = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))
    inputs = workflow["on"]["workflow_dispatch"]["inputs"]
    spec = inputs["openai_moderation_category_thresholds"]
    assert spec["default"] == ""
    step = _resolve_step()
    assert "inputs.openai_moderation_category_thresholds" in step["env"]["INPUT_THRESHOLDS"]
    assert "${{" not in step["run"]


def test_resolve_step_yields_the_decoded_terraform_default(tmp_path):
    out = tmp_path / "out"
    out.write_text("")
    env = {
        **os.environ,
        "INPUT_THRESHOLDS": "",
        "GITHUB_OUTPUT": str(out),
    }
    subprocess.run(
        ["bash", "-c", _resolve_step()["run"]],
        cwd=_VARIABLES_TF.parents[1],
        env=env,
        check=True,
        capture_output=True,
    )
    line = out.read_text().strip()
    assert line.startswith("value=")
    assert json.loads(line[len("value=") :]) == _terraform_default()
    assert _terraform_default() == {"violence": 0.6, "violence/graphic": 0.6}


def test_resolve_step_override_replaces_the_default(tmp_path):
    out = tmp_path / "out"
    out.write_text("")
    env = {**os.environ, "INPUT_THRESHOLDS": '{"violence": 0.8}', "GITHUB_OUTPUT": str(out)}
    subprocess.run(
        ["bash", "-c", _resolve_step()["run"]],
        cwd=_VARIABLES_TF.parents[1],
        env=env,
        check=True,
        capture_output=True,
    )
    assert json.loads(out.read_text().strip()[len("value=") :]) == {"violence": 0.8}
