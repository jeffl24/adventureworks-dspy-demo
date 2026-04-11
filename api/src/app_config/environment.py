"""
Compatibility layer: re-exports from settings.py.

Existing imports like `from src.app_config.environment import X` continue to work.
"""
import logging
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

import mlflow

from src.app_config.settings import get_settings

logger = logging.getLogger(__name__)


def _load_env_files() -> None:
    """
    Load env files in order.

    Load order:
    1. .env (base defaults)
    2. .env.{ENVIRONMENT} if exists (e.g. .env.local, .env.staging)
    3. os.environ wins (preserved from shell/Docker - setdefault semantics)

    Uses api/ as base directory (cwd when app runs).
    """
    base_dir = Path.cwd()
    if (base_dir / "src" / "app_config").exists():
        # Running from api/ (has src/app_config)
        pass
    elif (base_dir / "api").exists() and (base_dir / "api" / "src").exists():
        # Running from repo root
        base_dir = base_dir / "api"

    # Preserve vars already set (e.g. from Docker Compose environment)
    pre_existing = {k: os.environ[k] for k in list(os.environ.keys())}

    # 1. Load .env (base)
    env_file = base_dir / ".env"
    if env_file.exists():
        load_dotenv(env_file, override=True)

    # 2. Load .env.{ENVIRONMENT} if exists (overrides .env)
    environment = pre_existing.get("ENVIRONMENT") or os.getenv("ENVIRONMENT", "local")
    env_specific = base_dir / f".env.{environment}"
    if env_specific.exists():
        load_dotenv(env_specific, override=True)

    # 3. Restore pre-existing (os.environ wins)
    for k, v in pre_existing.items():
        os.environ[k] = v


_load_env_files()

# Lazy-load settings (after env files so os.environ is populated)
_settings = get_settings()

# Environment
ENVIRONMENT = _settings.environment
TRUTHY_VALUES = ("true", "t", "yes", "y", "1")

# Database Connection Strings
DEFAULT_DB_CONNECTION_STR = "postgresql+asyncpg://postgres:@postgres:5432/postgres"
APP_DB_CONNECTION_STRING = _settings.app_db_connection_string

# SQL agent target DB (AdventureWorks)
SQL_AGENT_CONNECTION_STRING = _settings.sql_agent_db_connection_string

# LLM Model Configuration (Gemini by default for local development)
DEFAULT_LLM_MODEL_ID = _settings.default_llm_model_id
QUERY_HANDLING_LLM_MODEL_ID = _settings.query_handling_llm_model_id
SQL_AGENT_LLM_MODEL_ID = _settings.sql_agent_llm_model_id_resolved
COMMENTARY_LLM_MODEL_ID = _settings.commentary_llm_model_id_resolved

ENABLE_DSPY_CACHE = _settings.enable_dspy_cache

AGENT_MAX_TOKEN_COUNT = 4096
QUERY_HANDLING_MAX_TOKEN_COUNT = 4096
AGENT_MODEL_TEMPERATURE = 0.3
QUERY_HANDLING_MODEL_TEMPERATURE = 0.3
MAX_SESSION_MESSAGES = 7

# Planning Configuration
MAX_PLANNING_TURNS = _settings.max_planning_turns

# Fact System Configuration
ENABLE_FACT_SYSTEM = _settings.enable_fact_system
FACT_EMBEDDING_MODEL = _settings.fact_embedding_model
FACT_EMBEDDING_DIMENSION = _settings.fact_embedding_dimension
FACT_SIMILARITY_THRESHOLD = _settings.fact_similarity_threshold

# Knowledge Base RAG System Configuration
ENABLE_KNOWLEDGE_SYSTEM = _settings.enable_knowledge_system
KNOWLEDGE_FOLDER_PATH = _settings.knowledge_folder_path
KNOWLEDGE_CHUNK_SIZE = _settings.knowledge_chunk_size
KNOWLEDGE_CHUNK_OVERLAP = _settings.knowledge_chunk_overlap
KNOWLEDGE_SIMILARITY_THRESHOLD = _settings.knowledge_similarity_threshold
KNOWLEDGE_MAX_RESULTS = _settings.knowledge_max_results
KNOWLEDGE_REINDEX_ON_STARTUP = _settings.knowledge_reindex_on_startup
KNOWLEDGE_EMBEDDING_MODEL = _settings.knowledge_embedding_model_resolved
KNOWLEDGE_EMBEDDING_DIMENSION = _settings.knowledge_embedding_dimension_resolved

# Agent overrides
AGENT_DATETIME_OVERRIDE = _settings.agent_datetime_override


def get_agent_datetime() -> str:
    """
    Get the date to use within agents.
    Uses override from environment variable if set, otherwise current date.

    Returns:
        Formatted date string (e.g., "Thursday July 3, 2025 at 15:30 UTC")
    """
    if AGENT_DATETIME_OVERRIDE:
        return AGENT_DATETIME_OVERRIDE
    return datetime.now().strftime("%A %B %d, %Y at %H:%M UTC")


async def startup() -> None:
    """Server startup actions"""

    if ENABLE_TRACING:
        await _configure_mlflow_tracing()


async def _configure_mlflow_tracing() -> None:
    """
    Configure MLflow tracing against the local MLflow container.
    """
    # Step 1: Enable DSPy autologging first
    mlflow.dspy.autolog()  # type: ignore
    logger.info("MLflow DSPy autologging enabled")

    # Step 2: Configure tracking URI and experiment
    try:
        logger.info(f"Setting MLflow tracking URI: {MLFLOW_TRACKING_URI}")
        mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)

        logger.info(f"Setting MLflow experiment: {MLFLOW_EXPERIMENT_NAME}")
        mlflow.set_experiment(MLFLOW_EXPERIMENT_NAME)

        # Enable async logging for better performance
        mlflow.config.enable_async_logging()
        logger.info("MLflow async logging enabled")

        logger.info("MLflow configured successfully for local server")

    except Exception as e:
        logger.warning(f"MLflow setup failed: {e}")
        logger.warning("Tracing will be disabled for this session")


# PGVector
PG_COLLECTION_NAME = _settings.pg_collection_name
RAG_AGENT_NAME = "rag_agent"

# API
ENABLE_TRACING = _settings.enable_tracing
CLIENT_APP_HOSTNAME = _settings.client_app_hostname
EC2_CLIENT_HOSTNAME = _settings.ec2_client_hostname
EMBEDDING_MODEL = _settings.embedding_model

# Config paths (relative to api/ cwd; ../config for local, config/ when copied into container)
AGENT_CONFIG_PATH = _settings.agent_config_path
SQL_AGENT_CONFIG_PATH = _settings.sql_agent_config_path
DB_SEED_FILE_PATH = _settings.db_seed_file_path
CORS_ALLOW_ORIGINS = _settings.cors_allow_origins

# MLflow
MLFLOW_TRACKING_URI = _settings.mlflow_tracking_uri
MLFLOW_EXPERIMENT_NAME = _settings.mlflow_experiment_name

# SQL Agent Database Overrides (consumed by my_agent/DatabaseManager.py via os.getenv)
SQL_AGENT_DB_HOST = _settings.sql_agent_db_host
SQL_AGENT_DB_PORT = _settings.sql_agent_db_port
SQL_AGENT_DB_NAME = _settings.sql_agent_db_name
SQL_AGENT_DB_USER = _settings.sql_agent_db_user
SQL_AGENT_DB_PASSWORD = _settings.sql_agent_db_password

# User Configuration
DEFAULT_USER_ROLE = _settings.default_user_role
USER_INPUT_MODERATION_ENABLED = _settings.user_input_moderation_enabled
SKIP_MIGRATIONS = _settings.skip_migrations
