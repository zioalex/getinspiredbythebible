"""BITB-143: db.connections.active observable gauge + db_pool_saturation alert."""

import importlib
import re
from pathlib import Path
from unittest.mock import patch

import pytest
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader, NumberDataPoint

import utils.metrics as metrics_mod

_MONITORING_TF = Path(__file__).resolve().parents[2] / "deployment" / "monitoring.tf"


class FakePool:
    def __init__(self, checked_out: int = 0, fail: bool = False) -> None:
        self._n = checked_out
        self._fail = fail

    def checkedout(self) -> int:
        if self._fail:
            raise RuntimeError("pool gone")
        return self._n


def test_callback_reports_checkedout_and_ceiling() -> None:
    cb = metrics_mod.make_db_pool_callback(FakePool(7), 20)
    obs = list(cb(None))  # type: ignore[arg-type]
    assert len(obs) == 1
    assert obs[0].value == 7
    assert obs[0].attributes == {"pool.ceiling": 20}


def test_callback_never_raises_and_yields_nothing_on_error() -> None:
    cb = metrics_mod.make_db_pool_callback(FakePool(fail=True), 20)
    assert list(cb(None)) == []  # type: ignore[arg-type]


def test_registration_is_idempotent_and_exports_via_reader() -> None:
    reader = InMemoryMetricReader()
    provider = MeterProvider(metric_readers=[reader])
    with (
        patch.object(metrics_mod, "_db_pool_gauge_registered", False),
        patch.object(metrics_mod, "meter", provider.get_meter("test")),
    ):
        assert metrics_mod.register_db_pool_gauge(FakePool(5), 20) is True
        assert metrics_mod.register_db_pool_gauge(FakePool(9), 20) is False
        data = reader.get_metrics_data()
    points = [
        (m.name, p.value, dict(p.attributes or {}))
        for rm in data.resource_metrics
        for sm in rm.scope_metrics
        for m in sm.metrics
        for p in m.data.data_points
        if isinstance(p, NumberDataPoint)
    ]
    assert points == [("db.connections.active", 5, {"pool.ceiling": 20})]


def test_database_module_registers_gauge_with_pool_ceiling() -> None:
    from config import settings
    from scripture import database

    with patch("utils.metrics.register_db_pool_gauge") as register:
        importlib.reload(database)
    register.assert_called_once()
    pool, ceiling = register.call_args.args
    assert ceiling == settings.db_pool_size + settings.db_max_overflow
    assert pool is database.engine.sync_engine.pool


def test_database_module_survives_registration_failure() -> None:
    from scripture import database

    with patch("utils.metrics.register_db_pool_gauge", side_effect=RuntimeError("boom")):
        importlib.reload(database)  # must not raise
    assert database.engine is not None


@pytest.fixture(scope="module")
def rule_body() -> str:
    text = _MONITORING_TF.read_text()
    m = re.search(
        r'resource "azurerm_monitor_scheduled_query_rules_alert_v2" "db_pool_saturation" \{(.*?)\n\}\n',
        text,
        re.DOTALL,
    )
    assert m, "db_pool_saturation rule missing"
    return m.group(1)


def test_alert_queries_gauge_at_80_percent_sev3(rule_body: str) -> None:
    assert 'name == "db.connections.active"' in rule_body
    assert 'customDimensions["pool.ceiling"]' in rule_body
    assert "peak >= 0.8" in rule_body
    assert re.search(r"^\s*severity\s*=\s*3\b", rule_body, re.MULTILINE)
    assert "breaching_bins >= 2" in rule_body  # sustained, not a single burst
    assert "cloud_RoleInstance" in rule_body  # per replica
    assert "BITB-143" in rule_body and "api/config.py" in rule_body
    assert "azurerm_monitor_action_group.ops_email[0].id" in rule_body
