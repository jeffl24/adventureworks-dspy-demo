"""Tests for app_config.settings module."""

import pytest

from src.app_config.settings import Settings, get_settings


def test_get_settings_returns_settings() -> None:
    """get_settings returns a Settings instance with valid structure."""
    s = get_settings()
    assert isinstance(s, Settings)
    assert s.environment in ("local", "staging", "production")
    assert "postgresql" in s.app_db_connection_string
    assert s.max_planning_turns >= 1
    assert 0 <= s.fact_similarity_threshold <= 1


def test_settings_resolved_properties() -> None:
    """Resolved properties fall back to defaults when optional fields are None."""
    s = Settings(
        default_llm_model_id="test/model",
        sql_agent_llm_model_id=None,
        commentary_llm_model_id=None,
    )
    assert s.sql_agent_llm_model_id_resolved == "test/model"
    assert s.commentary_llm_model_id_resolved == "test/model"
    assert s.knowledge_embedding_model_resolved == s.fact_embedding_model
    assert s.knowledge_embedding_dimension_resolved == s.fact_embedding_dimension


def test_settings_cors_stripped() -> None:
    """CORS origins string is stripped of outer whitespace."""
    s = Settings(cors_allow_origins="  a , b , c  ")
    assert s.cors_allow_origins == "a , b , c"
