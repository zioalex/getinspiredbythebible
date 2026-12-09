"""
Tests for configuration validation in config.py.

Tests ensure that Settings fails fast on invalid configurations
rather than allowing the app to start with broken settings.
"""

import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import Settings


def test_database_url_placeholder_rejected():
    """Test that placeholder DATABASE_URL is rejected."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://CONFIGURE_ME:CONFIGURE_ME@localhost:5432/bibledb",  # pragma: allowlist secret
        )
    error_msg = str(exc_info.value)
    assert "DATABASE_URL must be configured" in error_msg
    assert "placeholder value" in error_msg


def test_database_url_valid_passes():
    """Test that a valid DATABASE_URL passes validation."""
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
    )
    assert (
        settings.database_url
        == "postgresql://user:pass@localhost:5432/bibledb"  # pragma: allowlist secret
    )


def test_claude_requires_api_key():
    """Test that llm_provider=claude requires anthropic_api_key."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            llm_provider="claude",
            anthropic_api_key=None,
        )
    error_msg = str(exc_info.value)
    assert "anthropic_api_key is required when llm_provider=claude" in error_msg
    assert "ANTHROPIC_API_KEY" in error_msg


def test_claude_with_api_key_passes():
    """Test that llm_provider=claude with anthropic_api_key passes."""
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
        llm_provider="claude",
        anthropic_api_key="sk-ant-test123",  # pragma: allowlist secret
    )
    assert settings.llm_provider == "claude"
    assert settings.anthropic_api_key == "sk-ant-test123"  # pragma: allowlist secret


def test_openai_llm_provider_rejected():
    """llm_provider=openai has no implementation, so it must fail at start-up (BITB-304)."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            llm_provider="openai",
            openai_api_key="sk-test",  # pragma: allowlist secret
        )
    assert "llm_provider" in str(exc_info.value)


def test_openrouter_requires_api_key():
    """Test that llm_provider=openrouter requires openrouter_api_key."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            llm_provider="openrouter",
            openrouter_api_key=None,
        )
    error_msg = str(exc_info.value)
    assert "openrouter_api_key is required when llm_provider=openrouter" in error_msg
    assert "OPENROUTER_API_KEY" in error_msg


def test_ollama_no_key_required():
    """Test that llm_provider=ollama does not require API keys."""
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
        llm_provider="ollama",
        anthropic_api_key=None,
        openai_api_key=None,
        openrouter_api_key=None,
    )
    assert settings.llm_provider == "ollama"


def test_embedding_openai_requires_api_key():
    """Test that embedding_provider=openai requires openai_api_key."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            embedding_provider="openai",
            openai_api_key=None,
        )
    error_msg = str(exc_info.value)
    assert "openai_api_key is required when embedding_provider=openai" in error_msg
    assert "OPENAI_API_KEY" in error_msg


def test_embedding_azure_requires_endpoint_and_key():
    """Test that embedding_provider=azure_openai requires endpoint and key."""
    # Missing both endpoint and key
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            embedding_provider="azure_openai",
            azure_openai_endpoint=None,
            azure_openai_api_key=None,
        )
    error_msg = str(exc_info.value)
    assert "azure_openai_endpoint and azure_openai_api_key are required" in error_msg
    assert "azure_openai" in error_msg

    # Missing endpoint only
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            embedding_provider="azure_openai",
            azure_openai_endpoint=None,
            azure_openai_api_key="test-key",  # pragma: allowlist secret
        )
    error_msg = str(exc_info.value)
    assert "azure_openai_endpoint and azure_openai_api_key are required" in error_msg

    # Missing key only
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            embedding_provider="azure_openai",
            azure_openai_endpoint="https://example.openai.azure.com",
            azure_openai_api_key=None,
        )
    error_msg = str(exc_info.value)
    assert "azure_openai_endpoint and azure_openai_api_key are required" in error_msg


def test_embedding_dimensions_mismatch_detected():
    """Test that embedding dimension mismatches are detected."""
    # mxbai-embed-large requires 1024, not 768
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            embedding_model="mxbai-embed-large",
            embedding_dimensions=768,
        )
    error_msg = str(exc_info.value)
    assert "Embedding dimensions mismatch" in error_msg
    assert "mxbai-embed-large" in error_msg
    assert "1024" in error_msg
    assert "768" in error_msg

    # nomic-embed-text requires 768, not 1024
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            embedding_model="nomic-embed-text",
            embedding_dimensions=1024,
        )
    error_msg = str(exc_info.value)
    assert "Embedding dimensions mismatch" in error_msg
    assert "nomic-embed-text" in error_msg
    assert "768" in error_msg
    assert "1024" in error_msg


def test_embedding_dimensions_correct_passes():
    """Test that correct embedding dimensions pass validation."""
    # mxbai-embed-large with 1024
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
        embedding_model="mxbai-embed-large",
        embedding_dimensions=1024,
    )
    assert settings.embedding_dimensions == 1024

    # nomic-embed-text with 768
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
        embedding_model="nomic-embed-text",
        embedding_dimensions=768,
    )
    assert settings.embedding_dimensions == 768

    # Unknown model (no validation)
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
        embedding_model="custom-model",
        embedding_dimensions=512,
    )
    assert settings.embedding_dimensions == 512


def test_azure_openai_embedding_skips_dimension_validation():
    """Test that azure_openai embedding provider skips local-model dimension validation.

    Azure OpenAI uses a deployment name (e.g. text-embedding-3-small) and its own
    dimensions (1536), independent of the Ollama dimension_map. The embedding_model
    field defaults to 'mxbai-embed-large' and must not trigger a mismatch error.
    This is exactly the production configuration (EMBEDDING_PROVIDER=azure_openai,
    EMBEDDING_DIMENSIONS=1536, EMBEDDING_MODEL=mxbai-embed-large default).
    """
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
        embedding_provider="azure_openai",
        embedding_model="mxbai-embed-large",  # default value — not used by azure_openai
        embedding_dimensions=1536,  # text-embedding-3-small dimension
        azure_openai_endpoint="https://eastus.api.cognitive.microsoft.com/",
        azure_openai_api_key="test-key",  # pragma: allowlist secret
    )
    assert settings.embedding_provider == "azure_openai"
    assert settings.embedding_dimensions == 1536


def test_azure_openai_production_boot_config():
    """Reproduce the exact env-var combination injected by Terraform in production.

    Terraform sets: EMBEDDING_PROVIDER=azure_openai, EMBEDDING_DIMENSIONS=1536,
    AZURE_OPENAI_ENDPOINT=..., AZURE_OPENAI_API_KEY=...
    Terraform does NOT set EMBEDDING_MODEL — it stays at the Settings default
    ('mxbai-embed-large').

    This combination crashed the backend on every cold start because the
    validate_embedding_dimensions validator saw mxbai-embed-large + 1536 and
    raised: "mxbai-embed-large requires 1024 dimensions, but config has 1536".
    """
    # Simulating only the env vars Terraform injects (no EMBEDDING_MODEL override)
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
        embedding_provider="azure_openai",
        # embedding_model is intentionally omitted — falls back to default 'mxbai-embed-large'
        embedding_dimensions=1536,
        azure_openai_endpoint="https://eastus.api.cognitive.microsoft.com/",
        azure_openai_api_key="test-key",  # pragma: allowlist secret
    )
    # Must not raise — this was the production crash
    assert settings.embedding_provider == "azure_openai"
    assert settings.embedding_model == "mxbai-embed-large"  # default, unused by azure_openai
    assert settings.embedding_dimensions == 1536


def test_ollama_dimension_validation_still_enforced_after_azure_fix():
    """Regression: adding the azure_openai bypass must not disable Ollama validation.

    Ollama local models (mxbai-embed-large, nomic-embed-text) have fixed dimensions.
    The bypass is scoped only to azure_openai; ollama provider must still reject
    mismatched dimensions.
    """
    # mxbai-embed-large with wrong dimensions — must still fail for ollama
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            embedding_provider="ollama",
            embedding_model="mxbai-embed-large",
            embedding_dimensions=1536,  # wrong for ollama — should be 1024
        )
    error_msg = str(exc_info.value)
    assert "Embedding dimensions mismatch" in error_msg
    assert "mxbai-embed-large" in error_msg
    assert "1024" in error_msg


def test_azure_openai_known_deployment_dimension_mismatch_raises():
    """BITB-107: a recognized Azure deployment name must match its native size.

    text-embedding-3-small is 1536-dimensional; requesting 1024 (the Ollama
    default) is the exact mismatch that produced a silent 1024/1536 corpus
    mismatch before this validator covered azure_openai.
    """
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            embedding_provider="azure_openai",
            azure_embedding_deployment="text-embedding-3-small",
            embedding_dimensions=1024,
            azure_openai_endpoint="https://eastus.api.cognitive.microsoft.com/",
            azure_openai_api_key="test-key",  # pragma: allowlist secret
        )
    error_msg = str(exc_info.value)
    assert "Embedding dimensions mismatch" in error_msg
    assert "text-embedding-3-small" in error_msg
    assert "1536" in error_msg
    assert "EMBEDDING_DIMENSIONS" in error_msg


def test_azure_openai_known_deployment_correct_dimension_passes():
    """text-embedding-3-small + 1536 is the correct pairing and must pass."""
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
        embedding_provider="azure_openai",
        azure_embedding_deployment="text-embedding-3-small",
        embedding_dimensions=1536,
        azure_openai_endpoint="https://eastus.api.cognitive.microsoft.com/",
        azure_openai_api_key="test-key",  # pragma: allowlist secret
    )
    assert settings.embedding_dimensions == 1536


def test_azure_openai_unknown_deployment_skips_validation():
    """A custom/renamed deployment name is an escape hatch: we don't know its
    native size, so validation is skipped rather than guessing wrong."""
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
        embedding_provider="azure_openai",
        azure_embedding_deployment="my-custom-deployment",
        embedding_dimensions=1024,
        azure_openai_endpoint="https://eastus.api.cognitive.microsoft.com/",
        azure_openai_api_key="test-key",  # pragma: allowlist secret
    )
    assert settings.embedding_dimensions == 1024
    assert settings.azure_embedding_deployment == "my-custom-deployment"


def test_azure_credential_whitespace_is_stripped():
    """BITB-107: a trailing \\r/\\n on the endpoint or key (Windows line endings
    in a CI secret/var) must be stripped, not passed through to the HTTP client."""
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
        embedding_provider="azure_openai",
        embedding_dimensions=1536,
        azure_openai_endpoint="  https://eastus.api.cognitive.microsoft.com/\r\n",
        azure_openai_api_key="\ttest-key\r\n",  # pragma: allowlist secret
    )
    assert settings.azure_openai_endpoint == "https://eastus.api.cognitive.microsoft.com/"
    assert settings.azure_openai_api_key == "test-key"  # pragma: allowlist secret


def test_azure_deployment_whitespace_is_stripped():
    """A whitespace-padded AZURE_EMBEDDING_DEPLOYMENT must still resolve to a
    known entry in the dimension table (BITB-107)."""
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
        embedding_provider="azure_openai",
        azure_embedding_deployment=" text-embedding-3-small\r\n",
        embedding_dimensions=1536,
        azure_openai_endpoint="https://eastus.api.cognitive.microsoft.com/",
        azure_openai_api_key="test-key",  # pragma: allowlist secret
    )
    assert settings.azure_embedding_deployment == "text-embedding-3-small"


def test_azure_all_whitespace_api_key_treated_as_missing():
    """An all-whitespace AZURE_OPENAI_API_KEY (e.g. a secret that is just a
    stray \\r\\n) must normalize to None and trip the existing "required when
    embedding_provider=azure_openai" error, not silently reach the SDK."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            embedding_provider="azure_openai",
            azure_openai_endpoint="https://eastus.api.cognitive.microsoft.com/",
            azure_openai_api_key="   \r\n",  # pragma: allowlist secret
        )
    error_msg = str(exc_info.value)
    assert "azure_openai_endpoint and azure_openai_api_key are required" in error_msg


def test_turnstile_requires_keys_when_enabled():
    """Test that turnstile_enabled=true requires secret_key and site_key."""
    # Missing both keys
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            turnstile_enabled=True,
            turnstile_secret_key=None,
            turnstile_site_key=None,
        )
    error_msg = str(exc_info.value)
    # Should fail on secret_key first (validator checks secret_key, then site_key)
    assert "turnstile_secret_key is required when turnstile_enabled=true" in error_msg
    assert "TURNSTILE_SECRET_KEY" in error_msg

    # Missing secret_key only
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            turnstile_enabled=True,
            turnstile_secret_key=None,
            turnstile_site_key="test-site-key",  # pragma: allowlist secret
        )
    error_msg = str(exc_info.value)
    assert "turnstile_secret_key is required when turnstile_enabled=true" in error_msg

    # Missing site_key only
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
            turnstile_enabled=True,
            turnstile_secret_key="test-secret-key",  # pragma: allowlist secret
            turnstile_site_key=None,
        )
    error_msg = str(exc_info.value)
    assert "turnstile_site_key is required when turnstile_enabled=true" in error_msg
    assert "TURNSTILE_SITE_KEY" in error_msg


def test_turnstile_skips_validation_when_disabled():
    """Test that turnstile_enabled=false skips key validation."""
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
        turnstile_enabled=False,
        turnstile_secret_key=None,
        turnstile_site_key=None,
    )
    assert settings.turnstile_enabled is False


def test_valid_config_passes():
    """Test that a valid configuration with all defaults passes."""
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
        llm_provider="ollama",
        embedding_provider="ollama",
        turnstile_enabled=False,
    )
    assert settings.llm_provider == "ollama"
    assert settings.embedding_provider == "ollama"
    assert settings.turnstile_enabled is False


class TestHybridWeightsValidation:
    """Tests for hybrid search weight validation in Settings."""

    def test_valid_weights_0_7_and_0_3(self):
        """Default weights 0.7 + 0.3 are valid."""
        from config import Settings

        s = Settings(
            hybrid_search_semantic_weight=0.7,
            hybrid_search_keyword_weight=0.3,
        )
        assert abs(s.hybrid_search_semantic_weight + s.hybrid_search_keyword_weight - 1.0) < 0.01

    def test_valid_weights_0_5_and_0_5(self):
        """Equal split weights 0.5 + 0.5 are valid."""
        from config import Settings

        s = Settings(
            hybrid_search_semantic_weight=0.5,
            hybrid_search_keyword_weight=0.5,
        )
        assert s.hybrid_search_semantic_weight == 0.5

    def test_valid_weights_0_9_and_0_1(self):
        """Asymmetric weights 0.9 + 0.1 are valid."""
        from config import Settings

        s = Settings(
            hybrid_search_semantic_weight=0.9,
            hybrid_search_keyword_weight=0.1,
        )
        assert abs(s.hybrid_search_semantic_weight + s.hybrid_search_keyword_weight - 1.0) < 0.01

    def test_invalid_weights_sum_to_1_6(self):
        """Weights summing to 1.6 raise ValidationError."""
        from config import Settings

        try:
            Settings(
                hybrid_search_semantic_weight=0.8,
                hybrid_search_keyword_weight=0.8,
            )
            pytest.fail("Expected ValidationError for weights summing to 1.6")
        except Exception as e:
            error_msg = str(e)
            assert (
                "sum" in error_msg.lower() or "1.0" in error_msg or "weights" in error_msg.lower()
            )

    def test_negative_weight_raises(self):
        """Negative weight raises ValidationError."""
        from config import Settings

        try:
            Settings(
                hybrid_search_semantic_weight=-0.1,
                hybrid_search_keyword_weight=1.1,
            )
            pytest.fail("Expected ValidationError for negative weight")
        except Exception as e:
            assert "0.0" in str(e) or "between" in str(e).lower()

    def test_hybrid_search_enabled_by_default(self):
        """Hybrid search feature flag defaults to True (BITB-043)."""
        from config import Settings

        s = Settings()
        assert s.hybrid_search_enabled is True


# --------------------------------------------------------------------------- BITB-391


def _settings(**kw):
    return Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/bibledb",  # pragma: allowlist secret
        **kw,
    )


def test_openai_category_thresholds_default_empty():
    assert _settings().openai_moderation_category_thresholds == {}


def test_openai_category_thresholds_valid():
    s = _settings(openai_moderation_category_thresholds={"harassment/threatening": 0.3, "hate": 1})
    assert s.openai_moderation_category_thresholds == {"harassment/threatening": 0.3, "hate": 1.0}


def test_openai_category_thresholds_unknown_key_rejected():
    with pytest.raises(ValidationError, match="unknown category"):
        _settings(openai_moderation_category_thresholds={"harassment": 0.3})


@pytest.mark.parametrize("value", [0, -0.1, 1.01, 5])
def test_openai_category_thresholds_out_of_range_rejected(value):
    with pytest.raises(ValidationError, match="0 < v <= 1"):
        _settings(openai_moderation_category_thresholds={"violence": value})


def test_openai_category_thresholds_non_number_rejected():
    with pytest.raises(ValidationError, match="must be a number"):
        _settings(openai_moderation_category_thresholds={"violence": "high"})


def test_openai_category_thresholds_from_env_json(monkeypatch):
    monkeypatch.setenv(
        "OPENAI_MODERATION_CATEGORY_THRESHOLDS", '{"harassment/threatening": 0.3, "violence": 0.8}'
    )
    s = _settings()
    assert s.openai_moderation_category_thresholds == {
        "harassment/threatening": 0.3,
        "violence": 0.8,
    }


def test_openai_category_thresholds_from_env_blank_is_empty(monkeypatch):
    monkeypatch.setenv("OPENAI_MODERATION_CATEGORY_THRESHOLDS", "")
    assert _settings().openai_moderation_category_thresholds == {}


@pytest.mark.parametrize("raw", ["not json", '["violence"]', '{"nope": 0.3}', '{"violence": 0}'])
def test_openai_category_thresholds_bad_env_rejected(monkeypatch, raw):
    monkeypatch.setenv("OPENAI_MODERATION_CATEGORY_THRESHOLDS", raw)
    with pytest.raises(ValidationError):
        _settings()
