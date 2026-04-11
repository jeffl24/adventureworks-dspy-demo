"""
Configuration management for SQL Agent.
Supports multiple use cases and database configurations.
"""

import json
import logging
import os
from typing import Any, Optional
from pathlib import Path
from dataclasses import dataclass
from urllib.parse import urlparse

from src.app_config.environment import (
    SQL_AGENT_CONFIG_PATH,
    SQL_AGENT_DB_HOST,
    SQL_AGENT_DB_PORT,
    SQL_AGENT_DB_NAME,
    SQL_AGENT_DB_USER,
    SQL_AGENT_DB_PASSWORD,
)
from src.utilities.config_loader import load_json_config

logger = logging.getLogger(__name__)


def parse_connection_string(connection_string: str) -> dict[str, str]:
    """Parse a PostgreSQL connection string and extract database components.

    Supports formats like:
    - postgresql://username:password@host:port/database
    - postgresql+asyncpg://username:password@host:port/database

    Returns a dictionary with host, port, database, user, and password.
    """
    try:
        # urlparse handles postgresql+asyncpg:// just fine, no need to strip it
        parsed = urlparse(connection_string)

        return {
            "host": parsed.hostname or "localhost",
            "port": str(parsed.port) if parsed.port else "5432",
            "database": parsed.path.lstrip("/") if parsed.path else "database",
            "user": parsed.username or "postgres",
            "password": parsed.password or "",
        }
    except Exception as e:
        logger.warning(f"Failed to parse connection string: {e}")
        return {}


@dataclass
class DatabaseConfig:
    """Configuration for a database connection."""

    name: str
    host: str
    port: int
    database: str
    user: str
    password: str
    type: str = "postgresql"
    enabled: bool = True


@dataclass
class UseCaseConfig:
    """Configuration for a specific use case."""

    name: str
    description: str
    system_purpose: str
    primary_data_sources: list[str]
    data_source_description: str
    schema_context: str
    query_examples: list[str]
    result_analysis_context: str
    domain_knowledge: Optional[str] = None
    table_filtering: Optional[dict[str, Any]] = None


@dataclass
class SQLAgentConfig:
    """Complete configuration for SQL Agent."""

    use_case: str
    use_cases: dict[str, UseCaseConfig]
    databases: dict[str, DatabaseConfig]
    query_limits: dict[str, Any]
    safety: dict[str, Any]
    caching: dict[str, Any]


class SQLAgentConfigLoader:
    """Loads and manages SQL Agent configuration."""

    def __init__(
        self,
        config_path: str | None = None,
        connection_string: Optional[str] = None,
    ):
        self.config_path = config_path or SQL_AGENT_CONFIG_PATH
        self.connection_string = connection_string
        self._config: Optional[SQLAgentConfig] = None

    def load_config(self) -> SQLAgentConfig:
        """Load configuration from file with environment variable substitution."""
        try:
            # Debug logging
            logger.info(f"Loading SQL Agent config from: {self.config_path}")
            logger.info(f"Working directory: {Path.cwd()}")

            raw_config = load_json_config(self.config_path)

            # Debug logging: Check raw config tableFiltering before processing
            use_case_key = raw_config.get("useCase", "")
            use_case_data = raw_config.get("useCases", {}).get(use_case_key, {})
            table_filtering = use_case_data.get("tableFiltering", {})
            logger.info(f"Raw config tableFiltering from file: {table_filtering}")

            # Substitute environment variables
            processed_config = self._substitute_env_vars(raw_config)
            
            # Debug logging: Check processed config after env var substitution
            processed_use_case_key = processed_config.get("useCase", "")
            processed_use_case_data = processed_config.get("useCases", {}).get(processed_use_case_key, {})
            processed_table_filtering = processed_use_case_data.get("tableFiltering", {})
            logger.info(f"Processed config tableFiltering after env substitution: {processed_table_filtering}")

            # Parse configuration
            config = self._parse_config(processed_config)

            self._config = config
            
            # Debug logging: Check final parsed config
            use_case_config = config.use_cases.get(config.use_case)
            if use_case_config and use_case_config.table_filtering:
                logger.info(f"Final parsed config tableFiltering: {use_case_config.table_filtering}")
            else:
                logger.warning(f"No tableFiltering found in parsed config for use case: {config.use_case}")
            
            logger.info(f"Loaded SQL Agent config for use case: {config.use_case}")

            return config

        except Exception as e:
            logger.error(f"Failed to load SQL Agent configuration: {e}")
            raise RuntimeError(f"SQL Agent configuration loading failed: {e}") from e

    def _substitute_env_vars(self, config: dict[str, Any]) -> dict[str, Any]:
        """Recursively substitute environment variables in configuration."""
        if isinstance(config, dict):
            return {
                key: self._substitute_env_vars(value) for key, value in config.items()
            }
        elif isinstance(config, list):
            return [self._substitute_env_vars(item) for item in config]
        elif (
            isinstance(config, str) and config.startswith("${") and config.endswith("}")
        ):
            # Extract environment variable name
            env_var = config[2:-1]
            return os.getenv(env_var, config)  # Return original if env var not found
        else:
            return config

    def _parse_config(self, raw_config: dict[str, Any]) -> SQLAgentConfig:
        """Parse raw configuration into structured objects."""

        # Parse use cases
        use_cases = {}
        for use_case_key, use_case_data in raw_config["useCases"].items():
            domain_knowledge_str = None
            if "domainKnowledgeFromFile" in use_case_data and use_case_data["domainKnowledgeFromFile"] is not None:
                try:
                    dk_config = use_case_data["domainKnowledgeFromFile"]
                    if not isinstance(dk_config, dict):
                        logger.warning(f"domainKnowledgeFromFile for {use_case_key} is not a dict, skipping")
                    else:
                        file_path = dk_config["path"]
                        prompt_config = dk_config.get("prompt", {})
                        title = prompt_config.get("title", "DOMAIN KNOWLEDGE")

                        # Determine format: explicit `format` key wins,
                        # otherwise fall back to file extension.
                        dk_format = dk_config.get("format")
                        if not dk_format:
                            dk_format = (
                                "raw_markdown"
                                if file_path.lower().endswith(".md")
                                else "json_records"
                            )

                        if dk_format == "raw_markdown":
                            # Load the markdown file verbatim as a single
                            # block of prose that the signature can embed.
                            with open(file_path, "r", encoding="utf-8") as f:
                                raw_markdown = f.read()
                            domain_knowledge_str = f"{title}\n\n{raw_markdown}"
                        elif dk_format == "json_records":
                            data = load_json_config(file_path)
                            item_format = prompt_config["item_format"]
                            items_str = "\n".join(
                                [f"        - {item_format.format(**item)}" for item in data]
                            )
                            domain_knowledge_str = f"{title}\n{items_str}"
                        else:
                            raise ValueError(
                                f"Unsupported domainKnowledgeFromFile format "
                                f"'{dk_format}' for use case {use_case_key}"
                            )

                except FileNotFoundError as e:
                    raise FileNotFoundError(
                        f"Domain knowledge file not found: {file_path}"
                    ) from e

                except KeyError as e:
                    raise KeyError(
                        f"Domain knowledge config missing required key: {e.args}"
                    ) from e
                except Exception as e:
                    logger.error(f"Error loading domain knowledge for {use_case_key}: {e}")
                    raise

            use_cases[use_case_key] = UseCaseConfig(
                name=use_case_data["name"],
                description=use_case_data["description"],
                system_purpose=use_case_data["systemPurpose"],
                primary_data_sources=use_case_data["primaryDataSources"],
                data_source_description=use_case_data["dataSourceDescription"],
                schema_context=use_case_data["schemaContext"],
                query_examples=use_case_data["queryExamples"],
                result_analysis_context=use_case_data["resultAnalysisContext"],
                domain_knowledge=domain_knowledge_str,
                table_filtering=use_case_data.get("tableFiltering"),
            )

        # Parse databases
        databases = {}

        # If a connection string was provided directly, use it as base with env var overrides
        if self.connection_string:
            logger.info(
                "Using provided connection string as base for primary database configuration"
            )
            parsed_conn = parse_connection_string(self.connection_string)

            if parsed_conn:
                # Check for individual SQL_AGENT_DB_* environment variable overrides
                host = SQL_AGENT_DB_HOST or parsed_conn["host"]
                port_str = SQL_AGENT_DB_PORT or parsed_conn["port"]
                database = SQL_AGENT_DB_NAME or parsed_conn["database"]
                user = SQL_AGENT_DB_USER or parsed_conn["user"]
                password = SQL_AGENT_DB_PASSWORD or parsed_conn["password"]

                # Convert port to int
                try:
                    port = int(port_str)
                except (ValueError, TypeError):
                    logger.warning(
                        f"Invalid port '{port_str}' from connection string/override, using 5432"
                    )
                    port = 5432

                # Create primary database config from connection string + overrides
                databases["primary"] = DatabaseConfig(
                    name="Primary Database",
                    host=host,
                    port=port,
                    database=database,
                    user=user,
                    password=password,
                    type="postgresql",
                    enabled=True,
                )
            else:
                logger.error("Failed to parse provided connection string")

        # Parse databases from config file (will not override if connection string was used for primary)
        for db_key, db_data in raw_config["databases"].items():
            # Skip if we already created this database from connection string
            if self.connection_string and db_key == "primary":
                continue
            # Check if using new connectionString format or legacy individual fields
            if "connectionString" in db_data:
                # New format: parse connection string
                connection_string = db_data["connectionString"]
                parsed_conn = parse_connection_string(connection_string)

                if not parsed_conn:
                    logger.error(
                        f"Failed to parse connection string for database '{db_key}'"
                    )
                    continue

                # Convert port to int
                try:
                    port = int(parsed_conn["port"])
                except (ValueError, TypeError):
                    logger.warning(
                        f"Invalid port '{parsed_conn['port']}' for database '{db_key}', using 5432"
                    )
                    port = 5432

                databases[db_key] = DatabaseConfig(
                    name=db_data["name"],
                    host=parsed_conn["host"],
                    port=port,
                    database=parsed_conn["database"],
                    user=parsed_conn["user"],
                    password=parsed_conn["password"],
                    type=db_data.get("type", "postgresql"),
                    enabled=db_data.get("enabled", True),
                )

            else:
                # Legacy format: individual fields (kept for backward compatibility)
                # Handle port conversion more robustly
                port_value = db_data["port"]
                if isinstance(port_value, str):
                    if port_value.isdigit():
                        port = int(port_value)
                    else:
                        # Handle case where environment variable substitution failed
                        logger.warning(
                            f"Invalid port value '{port_value}' for database '{db_key}', using default port 5432"
                        )
                        port = 5432
                elif isinstance(port_value, int):
                    port = port_value
                else:
                    logger.warning(
                        f"Unknown port type '{type(port_value)}' for database '{db_key}', using default port 5432"
                    )
                    port = 5432

                databases[db_key] = DatabaseConfig(
                    name=db_data["name"],
                    host=db_data["host"],
                    port=port,
                    database=db_data["database"],
                    user=db_data["user"],
                    password=db_data["password"],
                    type=db_data.get("type", "postgresql"),
                    enabled=db_data.get("enabled", True),
                )

        return SQLAgentConfig(
            use_case=raw_config["useCase"],
            use_cases=use_cases,
            databases=databases,
            query_limits=raw_config["queryLimits"],
            safety=raw_config["safety"],
            caching=raw_config.get(
                "caching", {"enabled": True, "schemaTtlSeconds": 3600}
            ),
        )

    def get_current_use_case(self) -> UseCaseConfig:
        """Get the current use case configuration."""
        if not self._config:
            self.load_config()

        current_use_case = self._config.use_case
        if current_use_case not in self._config.use_cases:
            raise ValueError(
                f"Current use case '{current_use_case}' not found in configuration"
            )

        return self._config.use_cases[current_use_case]

    def get_primary_database(self) -> DatabaseConfig:
        """Get the primary database configuration."""
        if not self._config:
            self.load_config()

        primary_db = self._config.databases.get("primary")
        if primary_db and primary_db.enabled:
            return primary_db

        raise ValueError("No primary database found or enabled in configuration")

    def get_safety_config(self) -> dict[str, Any]:
        """Get safety configuration."""
        if not self._config:
            self.load_config()

        return self._config.safety

    def get_query_limits(self) -> dict[str, Any]:
        """Get query limits configuration."""
        if not self._config:
            self.load_config()

        return self._config.query_limits

    def get_caching_config(self) -> dict[str, Any]:
        """Get caching configuration."""
        if not self._config:
            self.load_config()

        return self._config.caching

    @property
    def config(self) -> SQLAgentConfig:
        """Get the loaded configuration."""
        if not self._config:
            self.load_config()
        return self._config


# Global config loader instance
_config_loader = None


def get_sql_agent_config(
    config_path: str | None = None,
    connection_string: Optional[str] = None,
) -> SQLAgentConfigLoader:
    """Get the global SQL Agent configuration loader."""
    global _config_loader
    if _config_loader is None:
        _config_loader = SQLAgentConfigLoader(config_path or SQL_AGENT_CONFIG_PATH, connection_string)
    return _config_loader


def reload_sql_agent_config(
    config_path: str | None = None,
    connection_string: Optional[str] = None,
) -> SQLAgentConfigLoader:
    """Reload the SQL Agent configuration."""
    global _config_loader
    _config_loader = SQLAgentConfigLoader(config_path or SQL_AGENT_CONFIG_PATH, connection_string)
    _config_loader.load_config()
    return _config_loader
