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
