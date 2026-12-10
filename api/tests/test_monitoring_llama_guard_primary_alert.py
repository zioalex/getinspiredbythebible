"""Guards the BITB-321 Llama Guard primary-failure-rate alert.

The secondary model recovers every request, so a dead primary is invisible to the
keyword-fallback burn rules and the end-to-end probe. `terraform validate` cannot see KQL,
so the contract is pinned textually.
"""

import re
from pathlib import Path

from tests.test_monitoring_alert_lookback import _rule_blocks

_REPO_ROOT = Path(__file__).resolve().parents[2]
_MONITORING_TF = _REPO_ROOT / "deployment" / "monitoring.tf"
_VARIABLES_TF = _REPO_ROOT / "deployment" / "variables.tf"
_METRICS_PY = _REPO_ROOT / "api" / "utils" / "metrics.py"

_RULE = "llama_guard_primary_failure_rate"
_METRIC = "llama_guard.primary_result_total"
_VAR = "llama_guard_primary_failure_alert_threshold"


def _body() -> str:
    rules = _rule_blocks(_MONITORING_TF.read_text())
    assert _RULE in rules, "llama_guard_primary_failure_rate rule missing (BITB-321)"
    return rules[_RULE]


def test_rule_exists_and_is_gated() -> None:
    body = _body()
    assert re.search(r"count\s*=\s*local\.alerts_enabled \? 1 : 0", body)
    assert "${local.name_prefix}-llama-guard-primary-failure-rate" in body


def test_cadence_is_pt1h() -> None:
    body = _body()
    assert re.search(r'evaluation_frequency\s*=\s*"PT1H"', body)
    assert re.search(r'window_duration\s*=\s*"PT1H"', body)


def test_query_uses_metric_and_outcome_dimension() -> None:
    body = _body()
    assert f'name == "{_METRIC}"' in body
    assert 'customDimensions["outcome"]' in body
    assert '"failed"' in body


def test_min_attempt_guard() -> None:
    match = re.search(r"where total >= (\d+)", _body())
    assert match and int(match.group(1)) >= 10


def test_threshold_from_variable() -> None:
    assert f"share > ${{var.{_VAR}}}" in _body()


def test_routes_to_ops_email() -> None:
    assert "azurerm_monitor_action_group.ops_email[0].id" in _body()


def test_variable_default_and_validation() -> None:
    text = _VARIABLES_TF.read_text()
    match = re.search(rf'variable\s+"{_VAR}"\s*\{{', text)
    assert match, "variable missing"
    block = text[match.end() : text.index("\n}\n", match.end())]
    assert re.search(r"default\s*=\s*0\.5\b", block)
    assert "validation {" in block


def test_metric_name_matches_registered_counter() -> None:
    source = _METRICS_PY.read_text()
    assert f'name="{_METRIC}"' in source, "metric renamed: update the alert KQL (BITB-321)"
