"""
12-factor config via pydantic-settings.

All env vars are typed and validated. Load order:
1. .env file (from api/ cwd)
2. os.environ (overrides file)
"""

from typing import Optional

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _is_url_or_arn(v: str) -> bool:
    """Check if value looks like a URL or SageMaker ARN."""
    if not v or not isinstance(v, str):
        return False
    v = v.strip()
    return (
        v.startswith("http://")
        or v.startswith("https://")
        or v.startswith("arn:aws:sagemaker:")
    )


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Core
    environment: str = Field(default="local", description="Environment: local, staging, production")
    debug: bool = Field(default=False, description="Debug mode")

    # Database
    app_db_connection_string: str = Field(
        default="postgresql+asyncpg://postgres:@postgres:5432/postgres",
        description="Main app database connection",
    )
    timescale_connection_string: str = Field(
        default="postgresql+asyncpg://postgres:@postgres:5432/timescale",
        description="TimescaleDB connection",
    )

    # LLM
    default_llm_model_id: str = Field(default="ollama/llama3.2", description="Default LLM model")
    query_handling_llm_model_id: str = Field(default="ollama/llama3.2", description="Query handling model")
    sql_agent_llm_model_id: Optional[str] = Field(default=None, description="SQL agent model (defaults to default)")
    commentary_llm_model_id: Optional[str] = Field(default=None, description="Commentary model (defaults to default)")
    enable_dspy_cache: bool = Field(default=True, description="Enable DSPy cache")

    # Planning
    max_planning_turns: int = Field(default=5, ge=1, description="Max planning turns")

    # Fact system
    enable_fact_system: bool = Field(default=True, description="Enable fact system")
    fact_embedding_model: str = Field(
        default="ibm-granite/granite-embedding-125m-english",
        description="Fact embedding model",
    )
    fact_embedding_dimension: int = Field(default=768, description="Fact embedding dimension")
    fact_similarity_threshold: float = Field(default=0.7, ge=0, le=1, description="Fact similarity threshold")

    # Knowledge base RAG
    enable_knowledge_system: bool = Field(default=True, description="Enable knowledge base RAG")
    knowledge_folder_path: str = Field(default="src/knowledge", description="Knowledge documents path")
    knowledge_chunk_size: int = Field(default=2000, description="Chunk size in characters")
    knowledge_chunk_overlap: int = Field(default=200, description="Chunk overlap in characters")
    knowledge_similarity_threshold: float = Field(default=0.7, ge=0, le=1, description="Knowledge similarity threshold")
    knowledge_max_results: int = Field(default=10, ge=1, description="Max retrieval results")
    knowledge_reindex_on_startup: bool = Field(default=True, description="Reindex on startup")
    knowledge_embedding_model: Optional[str] = Field(default=None, description="Defaults to fact_embedding_model")
    knowledge_embedding_dimension: Optional[int] = Field(default=None, description="Defaults to fact_embedding_dimension")

    # Agent
    agent_datetime_override: str = Field(default="", description="Override date for agents (demo)")

    # Reports / storage
    report_s3_bucket: Optional[str] = Field(default=None, description="S3 bucket for reports (None = local)")
    reports_storage_path: str = Field(default="/home/worker/api/reports", description="Local reports path")
    api_base_url: str = Field(default="http://localhost:8000", description="API base URL for signed URLs")

    # PGVector (env: PG_VECTOR_COLLECTION)
    pg_collection_name: str = Field(
        default="legal_contracts",
        description="PGVector collection name",
        validation_alias="PG_VECTOR_COLLECTION",
    )

    # API
    enable_tracing: bool = Field(default=False, description="Enable MLflow tracing")
    client_app_hostname: str = Field(default="http://localhost:5173", description="Client app hostname")
    ec2_client_hostname: str = Field(default="", description="EC2 frontend URL for CORS")
    embedding_model: str = Field(
        default="ibm-granite/granite-embedding-125m-english",
        description="Embedding model",
    )

    # Config paths
    agent_config_path: str = Field(default="../config/agent-config.json", description="Agent config path")
    sql_agent_config_path: str = Field(default="../config/sql-agent-config.json", description="SQL agent config path")
    db_seed_file_path: str = Field(default="../config/db-seed.json", description="DB seed file path")
    report_config_path: str = Field(
        default="../config/report/config/default/config.json",
        description="Report config path",
    )
    report_mapping_config_path: str = Field(
        default="../config/report/mapping_config.json",
        description="Report mapping config path",
    )
    tag_mapping_config_path: str = Field(
        default="../config/report/tag_mapping_config.json",
        description="Tag mapping config path",
    )
    cors_allow_origins: str = Field(default="", description="CORS allowed origins (comma-separated)")

    # MLflow
    mlflow_tracking_uri: str = Field(default="http://localhost:5000", description="MLflow tracking URI")
    mlflow_experiment_name: str = Field(default="Reporting-Agent", description="MLflow experiment name")

    # GitLab
    gitlab_access_token: Optional[str] = Field(default=None, description="GitLab access token")

    # SQL Agent DB overrides
    sql_agent_db_host: Optional[str] = Field(default=None, description="Override SQL agent DB host")
    sql_agent_db_port: Optional[str] = Field(default=None, description="Override SQL agent DB port")
    sql_agent_db_name: Optional[str] = Field(default=None, description="Override SQL agent DB name")
    sql_agent_db_user: Optional[str] = Field(default=None, description="Override SQL agent DB user")
    sql_agent_db_password: Optional[str] = Field(default=None, description="Override SQL agent DB password")

    # User
    default_user_role: str = Field(default="user", description="Default user role")
    user_input_moderation_enabled: bool = Field(default=False, description="Enable input moderation")
    skip_migrations: bool = Field(default=False, description="Skip DB migrations on startup")

    # JWT Authentication (Django SimpleJWT integration)
    jwt_auth_mode: str = Field(
        default="local",
        description="JWT auth mode: local (no verification), django (verify with JWT_SECRET_KEY), cognito (future)",
    )
    jwt_secret_key: str = Field(
        default="",
        description="Shared secret for HS256 (Django SECRET_KEY). Required when jwt_auth_mode=django.",
    )
    jwt_algorithm: str = Field(default="HS256", description="JWT signing algorithm (HS256 default for Django)")

    @field_validator("cors_allow_origins", mode="before")
    @classmethod
    def strip_cors(cls, v: str) -> str:
        return (v or "").strip()

    @field_validator("api_base_url", "client_app_hostname", "mlflow_tracking_uri", mode="after")
    @classmethod
    def validate_url_or_arn(cls, v: str) -> str:
        """Ensure URL-like fields are well-formed when non-empty."""
        if not v or not isinstance(v, str):
            return v or ""
        v = v.strip()
        if not v:
            return v
        # Must look like URL or SageMaker ARN
        if not _is_url_or_arn(v):
            raise ValueError(
                f"Expected URL or ARN (http://, https://, arn:aws:sagemaker:...), got: {v[:50]}..."
            )
        return v

    @model_validator(mode="after")
    def fail_fast_production(self) -> "Settings":
        """Fail fast on missing/invalid required vars in production."""
        if self.environment != "production":
            return self
        # In production, DB connections must not be default local values
        local_postgres = "postgres:@postgres:5432"
        if local_postgres in self.app_db_connection_string:
            raise ValueError(
                "APP_DB_CONNECTION_STRING appears to be default local value. "
                "Set production RDS connection in production."
            )
        if local_postgres in self.timescale_connection_string:
            raise ValueError(
                "TIMESCALE_CONNECTION_STRING appears to be default local value. "
                "Set production Timescale connection in production."
            )
        # When using Django JWT in production, secret must be set
        if self.jwt_auth_mode.lower() == "django" and not self.jwt_secret_key:
            raise ValueError(
                "JWT_SECRET_KEY is required when JWT_AUTH_MODE=django in production. "
                "Use the same secret as Django SECRET_KEY."
            )
        return self

    @property
    def sql_agent_llm_model_id_resolved(self) -> str:
        return self.sql_agent_llm_model_id or self.default_llm_model_id

    @property
    def commentary_llm_model_id_resolved(self) -> str:
        return self.commentary_llm_model_id or self.default_llm_model_id

    @property
    def knowledge_embedding_model_resolved(self) -> str:
        return self.knowledge_embedding_model or self.fact_embedding_model

    @property
    def knowledge_embedding_dimension_resolved(self) -> int:
        return self.knowledge_embedding_dimension if self.knowledge_embedding_dimension is not None else self.fact_embedding_dimension


# Singleton instance
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Return the application settings singleton."""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
