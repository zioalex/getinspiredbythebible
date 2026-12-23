"""Tests for scripts/db_url.py."""

import ssl
from pathlib import Path

import pytest

from db_url import asyncpg_engine_args

BASE = "postgresql://user:pw@host:5432/db"  # pragma: allowlist secret


@pytest.mark.parametrize("key", ["sslmode", "ssl"])
def test_verify_full_uses_a_verifying_context_not_a_url_parameter(key):
    url, args = asyncpg_engine_args(f"{BASE}?{key}=verify-full")
    assert url == "postgresql+asyncpg://user:pw@host:5432/db"  # pragma: allowlist secret
    assert args["ssl"].verify_mode == ssl.CERT_REQUIRED
    assert args["ssl"].check_hostname


def test_require_encrypts_without_verifying():
    _, args = asyncpg_engine_args(f"{BASE}?sslmode=require")
    assert args["ssl"].verify_mode == ssl.CERT_NONE


def test_disable_and_no_parameter():
    assert asyncpg_engine_args(f"{BASE}?sslmode=disable")[1] == {"ssl": False}
    assert asyncpg_engine_args(BASE)[1] == {}


def test_other_parameters_are_kept():
    url, _ = asyncpg_engine_args(f"{BASE}?sslmode=require&application_name=seed")
    assert url.endswith("/db?application_name=seed")


@pytest.mark.parametrize(
    "script", ["load_bible.py", "create_embeddings.py", "create_azure_embeddings.py"]
)
def test_seed_scripts_use_the_helper(script):
    source = (Path(__file__).parent / script).read_text()
    assert "asyncpg_engine_args(" in source
    assert '"sslmode=", "ssl="' not in source


def test_no_workflow_rewrites_sslmode_by_hand():
    """The same rewrite hid in inline Python in azure-deploy.yml and failed the deploy."""
    workflows = Path(__file__).resolve().parents[1] / ".github" / "workflows"
    offenders = [
        f.name
        for f in workflows.glob("*.yml")
        if "replace('sslmode=" in f.read_text() or 'replace("sslmode=' in f.read_text()
    ]
    assert offenders == []
