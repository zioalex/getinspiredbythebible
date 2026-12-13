"""Guards the BITB-394 prod wiring of OPENAI_MODERATION_CATEGORY_THRESHOLDS (BITB-391 AC2).

The app default is empty (one global threshold), so production only gets the per-category
values (violence and violence/graphic at 0.6) if Terraform sets the env var on the backend.
"""

import json
import re
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from config import Settings

_ROOT = Path(__file__).resolve().parents[2]
_MAIN_TF = _ROOT / "deployment" / "main.tf"
_VARS_TF = _ROOT / "deployment" / "variables.tf"
_MANIFEST = _ROOT / "scripts" / "env-manifest.yaml"
_ENV = "OPENAI_MODERATION_CATEGORY_THRESHOLDS"


def _block(text: str, header: str) -> str:
    start = text.index(header)
    open_idx = text.index("{", start)
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    raise AssertionError(f"unbalanced block for {header}")


def _tf_default() -> str:
    block = _block(_VARS_TF.read_text(), 'variable "openai_moderation_category_thresholds"')
    assert re.search(r"type\s*=\s*string", block)
    m = re.search(r'default\s*=\s*"((?:[^"\\]|\\.)*)"', block)
    assert m, "variable needs a string default"
    return json.loads(f'"{m.group(1)}"')


def test_variable_default_is_the_approved_values():
    assert json.loads(_tf_default()) == {"violence": 0.6, "violence/graphic": 0.6}


def test_variable_validates_json():
    block = _block(_VARS_TF.read_text(), 'variable "openai_moderation_category_thresholds"')
    assert "can(jsondecode(var.openai_moderation_category_thresholds))" in block


def test_backend_env_entry_uses_the_variable_next_to_failover_chain():
    tf = _MAIN_TF.read_text()
    m = re.search(
        rf'"{_ENV}"\s*=\s*\{{\s*value\s*=\s*var\.openai_moderation_category_thresholds\s*\}}', tf
    )
    assert m, f"{_ENV} env must be set from var.openai_moderation_category_thresholds"
    assert tf.index('"CONTENT_SAFETY_ML_FAILOVER_CHAIN"') < m.start() < tf.index('"TTS_ENABLED"')


def test_default_is_accepted_by_the_app_settings():
    settings = Settings(_env_file=None, **{"openai_moderation_category_thresholds": _tf_default()})
    assert settings.openai_moderation_category_thresholds == {
        "violence": 0.6,
        "violence/graphic": 0.6,
    }


def test_app_default_stays_empty():
    """BITB-391 contract: no override unless the deployment sets one."""
    assert Settings(_env_file=None).openai_moderation_category_thresholds == {}


def test_malformed_value_is_rejected_by_the_app():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, openai_moderation_category_thresholds="{not json")


def test_env_manifest_documents_it():
    manifest = yaml.safe_load(_MANIFEST.read_text())
    entries = manifest.get("variables", manifest)
    assert _ENV in entries
