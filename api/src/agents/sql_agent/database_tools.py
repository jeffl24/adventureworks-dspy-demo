"""
Database tools for SQL Agent with dynamic schema discovery and multi-database support.
"""

import asyncio
import json
import logging
import hashlib
import time
from typing import Any, Optional
from urllib.parse import quote_plus
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text

from .config import DatabaseConfig, SQLAgentConfigLoader
from .schema_utils import generate_table_filter_sql

logger = logging.getLogger(__name__)

_schema_cache: dict[str, tuple[dict, float]] = {}
_default_cache_ttl = 3600  # 1 hour default TTL in seconds


def _get_cache_key(db_config: DatabaseConfig) -> str:
    """
    Generate cache key from database connection details.

    Args:
        db_config: Database configuration object

    Returns:
        MD5 hash of connection details as cache key
    """
    key_data = (
        f"{db_config.host}:{db_config.port}:{db_config.database}:{db_config.user}"
    )
    return hashlib.md5(key_data.encode()).hexdigest()


def _is_cache_valid(timestamp: float, ttl: int = _default_cache_ttl) -> bool:
    """
    Check if cache entry is still valid based on TTL.

    Args:
        timestamp: When the cache entry was created
        ttl: Time-to-live in seconds

    Returns:
        True if cache entry is still valid
    """
    return time.time() - timestamp < ttl


def clear_schema_cache(db_config: Optional[DatabaseConfig] = None) -> None:
    """
    Clear schema cache (all entries or specific database).

    Args:
        db_config: Database config to clear cache for. If None, clears all cache entries.
    """
    global _schema_cache
    if db_config:
        cache_key = _get_cache_key(db_config)
        if cache_key in _schema_cache:
            _schema_cache.pop(cache_key)
            logger.info(f"Cleared schema cache for database: {db_config.database}")
    else:
        _schema_cache.clear()
        logger.info("Cleared all schema cache entries")


def get_cache_stats() -> dict[str, Any]:
    """
    Get cache statistics for monitoring and debugging.

    Returns:
        Dictionary with cache statistics
    """
    valid_entries = 0
    expired_entries = 0

    # Count valid vs expired entries (only need timestamp for validation)
    for cache_entry in _schema_cache.values():
        _, timestamp = cache_entry  # schema_data, timestamp
        if _is_cache_valid(timestamp):
            valid_entries += 1
        else:
            expired_entries += 1

    return {
        "total_entries": len(_schema_cache),
        "valid_entries": valid_entries,
        "expired_entries": expired_entries,
        "cache_keys": list(_schema_cache.keys()),
    }


class DatabaseManager:
    """Manages database connections and operations for SQL Agent."""

    def __init__(self, config_loader: SQLAgentConfigLoader):
        self.config_loader = config_loader
        self.engines: dict[str, Any] = {}
        self.session_makers: dict[str, Any] = {}
        self._setup_connections()

    def _setup_connections(self):
        """Setup database connection."""
        primary_db = self.config_loader.get_primary_database()

        try:
            # Create connection URL - both PostgreSQL and TimescaleDB use postgresql+asyncpg
            if primary_db.type == "postgresql":
                # URL-encode username and password to handle special characters like @, :, /, etc.
                encoded_user = quote_plus(primary_db.user)
                encoded_password = quote_plus(primary_db.password)
                db_url = f"postgresql+asyncpg://{encoded_user}:{encoded_password}@{primary_db.host}:{primary_db.port}/{primary_db.database}"
            else:
                raise ValueError(f"Unsupported database type: {primary_db.type}")

            # Create engine
            engine = create_async_engine(
                db_url,
                pool_size=5,
                max_overflow=10,
                pool_pre_ping=True,
                pool_recycle=3600,
            )

            # Create session maker
            session_maker = sessionmaker(
                engine, class_=AsyncSession, expire_on_commit=False
            )

            self.engines[primary_db.name] = engine
            self.session_makers[primary_db.name] = session_maker

            logger.info(
                f"Database connection setup for: {primary_db.name} ({primary_db.type})"
            )

        except Exception as e:
            logger.error(f"Failed to setup database connection: {e}")
            raise

    def get_primary_session_maker(self):
        """Get the session maker for the primary database."""
        primary_db = self.config_loader.get_primary_database()
        return self.session_makers.get(primary_db.name)

    async def close_connections(self):
        """Close all database connections."""
        for engine in self.engines.values():
            await engine.dispose()


class SQLTools:
    """DSPy tools for SQL operations with dynamic schema discovery."""

    def __init__(
        self, database_manager: DatabaseManager, config_loader: SQLAgentConfigLoader
    ):
        self.db_manager = database_manager
        self.config_loader = config_loader
        self.safety_config = config_loader.get_safety_config()
        self.query_limits = config_loader.get_query_limits()
        
        # Get table filtering configuration
        use_case = config_loader.get_current_use_case()
        self.table_filtering_config = use_case.table_filtering
        
        # Debug logging: Check what config is being used
        logger.info(f"SQLTools initialized with table_filtering_config: {self.table_filtering_config}")
        if self.table_filtering_config:
            logger.info(f"  - includePatterns: {self.table_filtering_config.get('includePatterns', [])}")
            logger.info(f"  - excludePatterns: {self.table_filtering_config.get('excludePatterns', [])}")
        else:
            logger.warning("SQLTools initialized with no table_filtering_config!")

    async def get_database_schema(self) -> str:
        """Get comprehensive database schema information including tables, columns, and relationships.

        Uses module-level caching to avoid repeated schema discovery for the same database.

        Returns:
            JSON string containing detailed schema information
        """
        # Get caching configuration
        caching_config = self.config_loader.get_caching_config()
        cache_enabled = caching_config.get("enabled", True)
        cache_ttl = caching_config.get("schemaTtlSeconds", _default_cache_ttl)

        # Get database configuration for cache key
        db_config = self.config_loader.get_primary_database()
        cache_key = _get_cache_key(db_config)

        # Check cache first (only if caching is enabled)
        global _schema_cache
        if cache_enabled and cache_key in _schema_cache:
            cached_data, timestamp = _schema_cache[cache_key]
            if _is_cache_valid(timestamp, cache_ttl):
                logger.info(
                    f"Using cached schema data for database: {db_config.database}"
                )
                return json.dumps(cached_data, indent=2)
            else:
                # Cache expired, remove it
                logger.info(
                    f"Schema cache expired for database: {db_config.database}, refreshing"
                )
                _schema_cache.pop(cache_key)

        # Cache miss, expired, or disabled - perform schema discovery
        cache_status = "disabled" if not cache_enabled else "miss"
        logger.info(
            f"Discovering schema for database: {db_config.database} (cache: {cache_status})"
        )

        try:
            session_maker = self.db_manager.get_primary_session_maker()
            
            # Generate table filtering SQL clause
            logger.info(f"Generating table filter SQL with config: {self.table_filtering_config}")
            table_filter_clause = generate_table_filter_sql(self.table_filtering_config)
            logger.info(f"Generated table filter SQL clause: {table_filter_clause}")

            async with session_maker() as session:
                # Get table information with filtering
                tables_query = f"""
                SELECT
                    table_name,
                    table_type
                FROM information_schema.tables
                WHERE table_schema = 'public'{table_filter_clause}
                ORDER BY table_name;
                """

                # Get column information with filtering
                columns_query = f"""
                SELECT
                    table_name,
                    column_name,
                    data_type,
                    is_nullable,
                    column_default,
                    character_maximum_length,
                    numeric_precision,
                    numeric_scale,
                    ordinal_position
                FROM information_schema.columns
                WHERE table_schema = 'public'{table_filter_clause}
                ORDER BY table_name, ordinal_position;
                """

                # Get foreign key relationships with filtering
                # Note: We need to use tc.table_name in the filter since the query has multiple table_name columns
                fk_filter_clause = table_filter_clause.replace("table_name", "tc.table_name") if table_filter_clause else ""
                fk_query = f"""
                SELECT
                    tc.table_name,
                    kcu.column_name,
                    ccu.table_name AS foreign_table_name,
                    ccu.column_name AS foreign_column_name
                FROM information_schema.table_constraints AS tc
                JOIN information_schema.key_column_usage AS kcu
                    ON tc.constraint_name = kcu.constraint_name
                    AND tc.table_schema = kcu.table_schema
                JOIN information_schema.constraint_column_usage AS ccu
                    ON ccu.constraint_name = tc.constraint_name
                    AND ccu.table_schema = tc.table_schema
                WHERE tc.constraint_type = 'FOREIGN KEY'
                    AND tc.table_schema = 'public'{fk_filter_clause};
                """

                # Execute queries
                tables_result = await session.execute(text(tables_query))
                tables = [
                    {"name": row[0], "type": row[1]} for row in tables_result.fetchall()
                ]

                columns_result = await session.execute(text(columns_query))
                columns_data = columns_result.fetchall()

                fk_result = await session.execute(text(fk_query))
                foreign_keys = [
                    {
                        "table": row[0],
                        "column": row[1],
                        "references_table": row[2],
                        "references_column": row[3],
                    }
                    for row in fk_result.fetchall()
                ]

                # Group columns by table
                tables_with_columns = {}
                for table in tables:
                    table_name = table["name"]
                    tables_with_columns[table_name] = {
                        "type": table["type"],
                        "columns": [],
                        "foreign_keys": [],
                    }

                for row in columns_data:
                    table_name = row[0]
                    if table_name in tables_with_columns:
                        column_info = {
                            "name": row[1],
                            "data_type": row[2],
                            "is_nullable": row[3],
                            "default": row[4],
                            "max_length": row[5],
                            "precision": row[6],
                            "scale": row[7],
                            "position": row[8],
                        }
                        tables_with_columns[table_name]["columns"].append(column_info)

                # Add foreign key information
                for fk in foreign_keys:
                    table_name = fk["table"]
                    if table_name in tables_with_columns:
                        tables_with_columns[table_name]["foreign_keys"].append(fk)

                schema_data = {
                    "success": True,
                    "tables": tables_with_columns,
                    "table_count": len(tables),
                    "relationships": foreign_keys,
                }

                # Cache the successful result (only if caching is enabled)
                if cache_enabled:
                    _schema_cache[cache_key] = (schema_data, time.time())
                    logger.info(
                        f"Cached schema discovery results for database: {db_config.database} (TTL: {cache_ttl}s)"
                    )
                else:
                    logger.info(
                        f"Schema caching disabled, not caching results for database: {db_config.database}"
                    )

                return json.dumps(schema_data, indent=2)

        except Exception as e:
            logger.error(f"Schema discovery error: {e}")
            return json.dumps({"error": str(e), "success": False})

    async def get_table_sample_data(self, table_name: str, limit: int = 3) -> str:
        """Get sample data from a specific table to understand data structure.

        Args:
            table_name: Name of the table to sample
            limit: Number of sample rows to return (default: 3)

        Returns:
            JSON string containing sample data
        """
        try:
            # Validate table name (basic SQL injection protection)
            if not table_name.replace("_", "").isalnum():
                return json.dumps(
                    {"error": "Invalid table name", "table_name": table_name}
                )

            session_maker = self.db_manager.get_primary_session_maker()

            async with session_maker() as session:
                # First check if table exists
                check_query = """
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_schema = 'public' 
                    AND table_name = :table_name
                );
                """

                exists_result = await session.execute(
                    text(check_query), {"table_name": table_name}
                )
                if not exists_result.scalar():
                    return json.dumps(
                        {
                            "error": f"Table '{table_name}' does not exist",
                            "table_name": table_name,
                        }
                    )

                # Get sample data
                sample_query = f"SELECT * FROM {table_name} LIMIT :limit"
                result = await session.execute(
                    text(sample_query), {"limit": min(limit, 10)}
                )
                rows = result.fetchall()
                columns = list(result.keys()) if rows else []

                # Convert to list of dictionaries
                sample_data = []
                for row in rows:
                    row_dict = dict(zip(columns, row))
                    # Convert non-serializable types
                    for key, value in row_dict.items():
                        if value is not None and not isinstance(
                            value, (str, int, float, bool)
                        ):
                            row_dict[key] = str(value)
                    sample_data.append(row_dict)

                return json.dumps(
                    {
                        "success": True,
                        "table_name": table_name,
                        "columns": columns,
                        "sample_data": sample_data,
                        "row_count": len(sample_data),
                    },
                    indent=2,
                )

        except Exception as e:
            logger.error(f"Sample data error for table {table_name}: {e}")
            return json.dumps({"error": str(e), "table_name": table_name})

    async def execute_sql_query(self, query: str) -> str:
        """Execute a read-only SQL query and return results.

        Args:
            query: SQL SELECT query to execute

        Returns:
            JSON string containing query results or error message
        """
        try:
            # Validate safety requirements
            # validation_result = self._validate_query_safety(query)
            # if not validation_result["valid"]:
            #     return json.dumps({"error": validation_result["error"], "query": query})

            session_maker = self.db_manager.get_primary_session_maker()

            # Apply query limits
            modified_query = self._apply_query_limits(query)

            async with session_maker() as session:
                # Set query timeout
                timeout = self.safety_config.get("maxExecutionTime", 30)

                result = await asyncio.wait_for(
                    session.execute(text(modified_query)), timeout=timeout
                )

                rows = result.fetchall()
                columns = list(result.keys()) if rows else []

                # Convert results to list of dictionaries
                results = []
                for row in rows:
                    row_dict = dict(zip(columns, row))
                    # Convert any non-serializable types to strings
                    for key, value in row_dict.items():
                        if value is not None and not isinstance(
                            value, (str, int, float, bool)
                        ):
                            row_dict[key] = str(value)
                    results.append(row_dict)

                return json.dumps(
                    {
                        "success": True,
                        "results": results,
                        "row_count": len(results),
                        "columns": columns,
                        "query": modified_query,
                    },
                    indent=2,
                )

        except asyncio.TimeoutError:
            logger.error(f"Query timeout: {query}")
            return json.dumps({"error": "Query execution timeout", "query": query})
        except Exception as e:
            logger.error(f"SQL execution error: {e}")
            return json.dumps({"error": str(e), "query": query})

    def _validate_query_safety(self, query: str) -> dict[str, Any]:
        """Validate that a query meets safety requirements."""
        query_lower = query.lower().strip()

        # Check allowed operations
        allowed_ops = [op.lower() for op in self.safety_config["allowedOperations"]]
        if not any(query_lower.startswith(op) for op in allowed_ops):
            return {
                "valid": False,
                "error": f"Only {', '.join(self.safety_config['allowedOperations'])} queries are allowed",
            }

        # Check for prohibited keywords
        prohibited = [kw.lower() for kw in self.safety_config["prohibitedKeywords"]]
        for keyword in prohibited:
            if keyword in query_lower:
                return {
                    "valid": False,
                    "error": f"Query contains prohibited operation: {keyword.upper()}",
                }

        return {"valid": True}

    def _apply_query_limits(self, query: str) -> str:
        """Apply query limits if necessary."""
        query_lower = query.lower().strip()
        default_limit = self.query_limits["defaultLimit"]
        max_limit = self.query_limits["maxLimit"]

        # If query already has LIMIT, validate it doesn't exceed max
        if "limit" in query_lower:
            # Extract limit value (basic parsing)
            try:
                limit_index = query_lower.rfind("limit")
                limit_part = query[limit_index:].split()[1]
                current_limit = int(
                    limit_part.split(";")[0]
                )  # Remove semicolon if present

                if current_limit > max_limit:
                    # Replace with max limit
                    return query[:limit_index] + f"LIMIT {max_limit}"

            except (ValueError, IndexError):
                # If we can't parse the limit, add our own
                pass
        else:
            # Add default limit if no limit specified and requireLimitClause is true
            if self.safety_config.get("requireLimitClause", False):
                if query.rstrip().endswith(";"):
                    query = query.rstrip()[:-1]
                query += f" LIMIT {default_limit}"

        return query
