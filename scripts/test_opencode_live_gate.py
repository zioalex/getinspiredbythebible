"""Which plugin load failures fail the live-config gate (BITB-280, BITB-491)."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("test-opencode-config-live.py")
spec = importlib.util.spec_from_file_location("live_gate", SCRIPT)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


@pytest.mark.parametrize(
    "path,strict",
    [
        (f"file://{gate.REPO_ROOT}/.opencode/plugin/task-reliability.ts", True),
        (f"file://{gate.REPO_ROOT}/.opencode/lib/helper.ts", False),
        ("file:///elsewhere/.opencode/plugin/task-reliability.ts", False),
        ("some-npm-plugin@1.0.0", False),
    ],
)
def test_repo_plugins_are_strict_without_being_listed(monkeypatch, path, strict):
    monkeypatch.setattr(gate, "parse_load_failures", lambda _: [(path, "boom")])
    failures, warnings = gate.classify_load_failures("", [])
    assert (len(failures), len(warnings)) == ((1, 0) if strict else (0, 1))
