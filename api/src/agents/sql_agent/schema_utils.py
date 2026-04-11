"""
Shared utilities for SQL schema extraction and management across planner sub-agents.
"""

import json
import logging
from typing import Optional, Any
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class TableInfo(BaseModel):
    """Information about a specific database table."""

    name: str
    description: str
    table_schema: dict[str, Any]  # Raw schema definition for this table


class DatabaseSchemaInfo(BaseModel):
    """Comprehensive database schema information for SQL generation."""

    summary: str  # High-level database overview
    recommendations: str  # Query approach guidance
    tables: list[TableInfo]  # Relevant tables with descriptions and schemas


class SchemaExtractor:
    """Utility class for extracting schema information from various sources."""

    # Structured schema markers for reliable extraction
    SCHEMA_START_MARKER = "<!--SCHEMA_JSON_START-->"
    SCHEMA_END_MARKER = "<!--SCHEMA_JSON_END-->"

    @classmethod
    def create_structured_schema_storage(cls, schema_info: str) -> str:
        """
        Create a structured storage format for schema information that can be reliably extracted later.

        Args:
            schema_info: The schema information to store

        Returns:
            Structured format with markers for reliable extraction
        """
        schema_data = {
            "schema_info": schema_info,
            "extraction_version": "1.0",
            "type": "database_schema",
        }

        json_str = json.dumps(schema_data, separators=(",", ":"))  # Compact JSON
        return f"{cls.SCHEMA_START_MARKER}{json_str}{cls.SCHEMA_END_MARKER}"


def get_schema_from_context_or_cache(context, logger_instance=None) -> Optional[str]:
    """
    Get structured schema data from current session step results or module-level cache.

    Args:
        context: PlannerContext object
        logger_instance: Optional logger instance

    Returns:
        JSON string containing structured schema data (tables, columns, types, etc.) if found, None otherwise
    """
    log = logger_instance or logger

    # First check current step results (within current planning session)
    for step_result in context.step_results:
        if step_result["action"] == "sql" and step_result["agent_response"].success:
            schema_data = (
                step_result["agent_response"]
                .get_detailed_results()
                .get("schema_data", "")
            )
            if schema_data:
                log.info("Found structured schema data in current session step results")
                return schema_data

    # Fallback to module-level cache (from previous sessions or earlier discovery)
    try:
        from .config import get_sql_agent_config
        from .database_tools import _get_cache_key, _schema_cache, _is_cache_valid

        config_loader = get_sql_agent_config()
        caching_config = config_loader.get_caching_config()
        cache_enabled = caching_config.get("enabled", True)
        cache_ttl = caching_config.get("schemaTtlSeconds", 3600)

        if cache_enabled:
            db_config = config_loader.get_primary_database()
            cache_key = _get_cache_key(db_config)

            if cache_key in _schema_cache:
                cached_data, timestamp = _schema_cache[cache_key]
                if _is_cache_valid(timestamp, cache_ttl):
                    log.info("Found structured schema data in module-level cache")
                    # Return the structured schema data directly from cache
                    import json

                    return json.dumps(cached_data, indent=2)
                else:
                    log.debug("Schema cache expired, removing expired entry")
                    _schema_cache.pop(cache_key)

    except Exception as e:
        log.warning(f"Error checking schema cache: {e}")

    return None


def convert_glob_to_sql_like(pattern: str) -> str:
    """
    Convert a glob pattern to SQL LIKE pattern.
    
    Args:
        pattern: Glob pattern (e.g., "sqlth_data_1_*")
        
    Returns:
        SQL LIKE pattern (e.g., "sqlth_data_1_%")
    """
    # Convert glob wildcards to SQL LIKE wildcards
    # * becomes % (matches any sequence of characters)
    # ? becomes _ (matches any single character)
    sql_pattern = pattern.replace("*", "%").replace("?", "_")
    return sql_pattern


def generate_table_filter_sql(table_filtering_config: Optional[dict]) -> str:
    """
    Generate SQL WHERE clause for filtering tables based on configuration.
    
    Args:
        table_filtering_config: Configuration dict with 'includePatterns' and/or 'excludePatterns' lists
        
    Returns:
        SQL WHERE clause string to append to table discovery queries
        
    Logic:
        - If 'includePatterns' is specified and non-empty, only tables matching those patterns are included
        - If 'excludePatterns' is specified and non-empty, tables matching exclude patterns are excluded
        - Both can be used together: include patterns are applied first, then exclude patterns filter out from that set
        - If neither is specified or both are empty, no filtering is applied
        
    Examples:
        - includePatterns: ["sqlth_data_1_*"], excludePatterns: ["sqlth_data_1_2025_06"]
          → Includes all sqlth_data_1_* tables EXCEPT sqlth_data_1_2025_06
        - includePatterns: [], excludePatterns: ["temp_*", "log_*"] 
          → Includes all tables EXCEPT those matching temp_* or log_*
        - includePatterns: ["data_*"], excludePatterns: []
          → Includes only tables matching data_*
    """
    if not table_filtering_config:
        return ""
        
    include_patterns = table_filtering_config.get("includePatterns", [])
    exclude_patterns = table_filtering_config.get("excludePatterns", [])
    
    conditions = []
    
    # Apply include patterns if specified
    if include_patterns:
        like_conditions = []
        for pattern in include_patterns:
            sql_pattern = convert_glob_to_sql_like(pattern)
            like_conditions.append(f"table_name LIKE '{sql_pattern}'")
        
        include_clause = f"({' OR '.join(like_conditions)})"
        conditions.append(include_clause)
        logger.info(f"Table filtering: applying include patterns: {include_patterns}")
    
    # Apply exclude patterns if specified
    if exclude_patterns:
        not_like_conditions = []
        for pattern in exclude_patterns:
            sql_pattern = convert_glob_to_sql_like(pattern)
            not_like_conditions.append(f"table_name NOT LIKE '{sql_pattern}'")
        
        exclude_clause = f"({' AND '.join(not_like_conditions)})"
        conditions.append(exclude_clause)
        logger.info(f"Table filtering: applying exclude patterns: {exclude_patterns}")
    
    # Combine conditions with AND
    if conditions:
        where_clause = f" AND {' AND '.join(conditions)}"
        return where_clause
    else:
        logger.info("Table filtering: no filtering configured")
        return ""
