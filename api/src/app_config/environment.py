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
    Load env files in order (Phase B: environment file separation).

    Load order:
    1. .env (base defaults)
    2. .env.{ENVIRONMENT} if exists (e.g. .env.local, .env.staging)
    3. os.environ wins (preserved from ECS/shell - setdefault semantics)

    Uses api/ as base directory (cwd when app runs).
    """
    base_dir = Path.cwd()
    if (base_dir / "src" / "app_config").exists():
        # Running from api/ (has src/app_config)
        pass
    elif (base_dir / "api").exists() and (base_dir / "api" / "src").exists():
        # Running from repo root
        base_dir = base_dir / "api"

    # Preserve vars already set (e.g. from ECS task definition)
    pre_existing = {k: os.environ[k] for k in list(os.environ.keys())}

    # 1. Load .env (base)
    env_file = base_dir / ".env"
    if env_file.exists():
        load_dotenv(env_file, override=True)

    # 2. Load .env.{ENVIRONMENT} if exists (overrides .env)
    # Use pre_existing ENVIRONMENT so ECS value drives which file we load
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

DEFAULT_TIMESCALE_CONNECTION_STR = "postgresql+asyncpg://postgres:@postgres:5432/timescale"
TIMESCALE_CONNECTION_STRING = _settings.timescale_connection_string

# LLM Model Configuration (defaults to Ollama for local development)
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
    Configure MLflow tracing with proper error handling.

    For AWS SageMaker MLflow, this requires:
    1. Valid AWS credentials (AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY or AWS_PROFILE)
    2. Proper IAM permissions for the SageMaker MLflow tracking server

    Reference implementation: dspy-example/dspy_memory_example.py
    """
    # Step 1: Enable DSPy autologging first
    mlflow.dspy.autolog()  # type: ignore
    logger.info("MLflow DSPy autologging enabled")

    # Step 2: Configure tracking URI and experiment
    is_sagemaker = MLFLOW_TRACKING_URI.startswith("arn:aws:sagemaker")

    try:
        # Validate AWS credentials if using SageMaker
        if is_sagemaker:
            _validate_aws_credentials()

        logger.info(f"Setting MLflow tracking URI: {MLFLOW_TRACKING_URI}")
        mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)

        logger.info(f"Setting MLflow experiment: {MLFLOW_EXPERIMENT_NAME}")
        mlflow.set_experiment(MLFLOW_EXPERIMENT_NAME)

        # Enable async logging for better performance
        mlflow.config.enable_async_logging()
        logger.info("MLflow async logging enabled")

        logger.info(
            f"MLflow configured successfully for {'SageMaker' if is_sagemaker else 'local'}"
        )

    except Exception as e:
        logger.warning(f"MLflow setup failed: {e}")
        if is_sagemaker:
            logger.warning("Possible causes:")
            logger.warning(
                "  1. Missing AWS credentials (AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY or AWS_PROFILE)"
            )
            logger.warning("  2. Incorrect SageMaker tracking server ARN")
            logger.warning("  3. Insufficient IAM permissions")

            # Fallback to local MLflow if available
            fallback_uri = "http://mlflow:5000"
            logger.warning(f"Falling back to local MLflow: {fallback_uri}")
            try:
                mlflow.set_tracking_uri(fallback_uri)
                mlflow.set_experiment(MLFLOW_EXPERIMENT_NAME)
                mlflow.config.enable_async_logging()
                logger.info("MLflow fallback to local server successful")
            except Exception as fallback_error:
                logger.error(f"MLflow fallback also failed: {fallback_error}")
                logger.error("Tracing will be disabled for this session")


def _validate_aws_credentials() -> None:
    """
    Validate that AWS credentials are available for SageMaker MLflow.

    Logs a warning if no explicit credentials are found, but does not fail
    since credentials may come from instance metadata (ECS/EC2).
    """
    has_explicit_creds = os.getenv("AWS_ACCESS_KEY_ID") and os.getenv(
        "AWS_SECRET_ACCESS_KEY"
    )
    has_profile = os.getenv("AWS_PROFILE")
    has_role = os.getenv("AWS_ROLE_ARN")  # For assumed roles

    # In ECS/EC2, credentials may come from instance metadata
    # So we just log a warning instead of failing
    if not (has_explicit_creds or has_profile or has_role):
        logger.warning(
            "No explicit AWS credentials found. "
            "Relying on instance metadata or default credential chain. "
            "Set AWS_ACCESS_KEY_ID/AWS_SECRET_ACCESS_KEY or AWS_PROFILE for explicit credentials."
        )


# Local Storage Configuration
REPORT_S3_BUCKET = _settings.report_s3_bucket  # None = local storage
REPORTS_STORAGE_PATH = _settings.reports_storage_path
API_BASE_URL = _settings.api_base_url

# Agent Configuration
# Using native DSPy tools for all implementations

# PGVector
PG_COLLECTION_NAME = _settings.pg_collection_name
RAG_AGENT_NAME = "rag_agent"

# API
ENABLE_TRACING = _settings.enable_tracing
CLIENT_APP_HOSTNAME = _settings.client_app_hostname
EC2_CLIENT_HOSTNAME = _settings.ec2_client_hostname
EMBEDDING_MODEL = _settings.embedding_model
DOCUMENT_BUCKET = None  # Not used in local mode

# Config paths (relative to api/ cwd; ../config for local, config/ when copied into container)
AGENT_CONFIG_PATH = _settings.agent_config_path
SQL_AGENT_CONFIG_PATH = _settings.sql_agent_config_path
DB_SEED_FILE_PATH = _settings.db_seed_file_path
REPORT_CONFIG_PATH = _settings.report_config_path
REPORT_MAPPING_CONFIG_PATH = _settings.report_mapping_config_path
TAG_MAPPING_CONFIG_PATH = _settings.tag_mapping_config_path
CORS_ALLOW_ORIGINS = _settings.cors_allow_origins

# MLflow
MLFLOW_TRACKING_URI = _settings.mlflow_tracking_uri
MLFLOW_EXPERIMENT_NAME = _settings.mlflow_experiment_name

# Gitlab
GITLAB_ACCESS_TOKEN = _settings.gitlab_access_token
OPENAPI_SPEC_FILE = "gitlab-openapi-spec.yaml"
API_AGENT_NAME = "api_agent"

# SQL Agent Database
SQL_AGENT_CONNECTION_STRING = TIMESCALE_CONNECTION_STRING

# SQL Agent Database Overrides
SQL_AGENT_DB_HOST = _settings.sql_agent_db_host
SQL_AGENT_DB_PORT = _settings.sql_agent_db_port
SQL_AGENT_DB_NAME = _settings.sql_agent_db_name
SQL_AGENT_DB_USER = _settings.sql_agent_db_user
SQL_AGENT_DB_PASSWORD = _settings.sql_agent_db_password

# User Configuration
DEFAULT_USER_ROLE = _settings.default_user_role
USER_INPUT_MODERATION_ENABLED = _settings.user_input_moderation_enabled
SKIP_MIGRATIONS = _settings.skip_migrations
