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
