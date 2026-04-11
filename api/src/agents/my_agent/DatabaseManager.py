import psycopg2
from psycopg2 import pool
from typing import List, Any, Tuple, Optional
import os
import time
from dotenv import load_dotenv
from src.agents.my_agent.logger import agent_logger as log

load_dotenv()


class DatabaseManager:
    # Class-level connection pool and schema cache (shared across instances)
    _connection_pool: Optional[pool.ThreadedConnectionPool] = None
    _schema_cache: Optional[str] = None
    _schema_cache_initialized: bool = False
    
    # Only fetch schema for these specific tables (tags and telemetry tables)
    RELEVANT_TABLES = [
        'tags',
        'tags_telemetry_big_ints',
        'tags_telemetry_booleans',
        'tags_telemetry_bytestrings',
        'tags_telemetry_datetimes',
        'tags_telemetry_big_doubles',
        'tags_telemetry_floats',
        'tags_telemetry_ints',
        'tags_telemetry_strings',
    ]

    def __init__(self):
        # TimescaleDB connection parameters (from SQL_AGENT_DB_* env vars in .env)
        self.host = os.getenv("SQL_AGENT_DB_HOST")
        self.port = os.getenv("SQL_AGENT_DB_PORT")
        self.database = os.getenv("SQL_AGENT_DB_NAME")
        self.username = os.getenv("SQL_AGENT_DB_USER")
        self.password = os.getenv("SQL_AGENT_DB_PASSWORD")

        # Validate required environment variables
        missing_vars = []
        if not self.host:
            missing_vars.append("SQL_AGENT_DB_HOST")
        if not self.port:
            missing_vars.append("SQL_AGENT_DB_PORT")
        if not self.database:
            missing_vars.append("SQL_AGENT_DB_NAME")
        if not self.username:
            missing_vars.append("SQL_AGENT_DB_USER")
        if not self.password:
            missing_vars.append("SQL_AGENT_DB_PASSWORD")

        if missing_vars:
            raise ValueError(f"Missing required environment variables: {', '.join(missing_vars)}")

        # Initialize connection pool if not already done
        if DatabaseManager._connection_pool is None:
            self._init_connection_pool()

        log.info(
            f"DatabaseManager initialized for {self.host}:{self.port}/{self.database}"
        )

    def _init_connection_pool(self):
        """Initialize the connection pool with keepalive settings."""
        try:
            # Close existing pool if any
            if DatabaseManager._connection_pool is not None:
                try:
                    DatabaseManager._connection_pool.closeall()
                except Exception:
                    pass
                DatabaseManager._connection_pool = None

            DatabaseManager._connection_pool = pool.ThreadedConnectionPool(
                minconn=1,
                maxconn=5,
                host=self.host,
                port=self.port,
                database=self.database,
                user=self.username,
                password=self.password,
                sslmode="require",
                # Keepalive settings to prevent stale connections
                keepalives=1,
                keepalives_idle=30,  # Send keepalive after 30 seconds of idle
                keepalives_interval=10,  # Retry keepalive every 10 seconds
                keepalives_count=5,  # Fail after 5 failed keepalives
                connect_timeout=10,  # 10 second connection timeout
            )
            log.info("Connection pool initialized with keepalive settings")
        except Exception as e:
            log.error(f"Failed to create connection pool: {e}")
            raise

    def _is_connection_alive(self, conn) -> bool:
        """Check if a connection is still alive."""
        try:
            # Use a simple query to test the connection
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
            cursor.close()
            return True
        except Exception:
            return False

    def _get_connection(self, max_retries: int = 3):
        """Get a valid connection from the pool with retry logic."""
        for attempt in range(max_retries):
            try:
                if DatabaseManager._connection_pool is None:
                    self._init_connection_pool()
                
                conn = DatabaseManager._connection_pool.getconn()
                
                # Test if connection is alive
                if not self._is_connection_alive(conn):
                    log.warning(f"Stale connection detected (attempt {attempt + 1}/{max_retries}), getting fresh connection")
                    # Close the stale connection and remove from pool
                    try:
                        DatabaseManager._connection_pool.putconn(conn, close=True)
                    except Exception:
                        pass
                    
                    # If all retries failed, reinitialize the pool
                    if attempt == max_retries - 1:
                        log.warning("Reinitializing connection pool due to stale connections")
                        self._init_connection_pool()
                        conn = DatabaseManager._connection_pool.getconn()
                    else:
                        continue
                
                return conn
                
            except Exception as e:
                log.error(f"Error getting connection (attempt {attempt + 1}/{max_retries}): {e}")
                if attempt == max_retries - 1:
                    # Last attempt - try reinitializing the pool
                    log.warning("Reinitializing connection pool after connection failures")
                    self._init_connection_pool()
                    return DatabaseManager._connection_pool.getconn()
                time.sleep(0.5)  # Brief pause before retry

        raise Exception("Failed to get database connection after all retries")

    def _return_connection(self, conn, close: bool = False):
        """Return a connection to the pool."""
        if DatabaseManager._connection_pool is not None:
            try:
                DatabaseManager._connection_pool.putconn(conn, close=close)
            except Exception as e:
                log.warning(f"Error returning connection to pool: {e}")

    def get_schema(self, max_retries: int = 2) -> str:
        """
        Retrieve the database schema from TimescaleDB.
        Uses caching to avoid repeated fetches.
        """
        # Return cached schema if available
        if DatabaseManager._schema_cache_initialized and DatabaseManager._schema_cache:
            log.info("Using cached schema")
            return DatabaseManager._schema_cache

        last_error = None
        
        for attempt in range(max_retries):
            conn = None
            try:
                log.db_call("Fetching database schema (one-time)...")
                conn = self._get_connection()
                cursor = conn.cursor()

                # Build the table list for the query
                table_list = ", ".join([f"'{t}'" for t in self.RELEVANT_TABLES])

                # Query only the relevant tables (tags and telemetry tables)
                cursor.execute(
                    f"""
                    SELECT 
                        t.table_name,
                        c.column_name,
                        c.data_type,
                        c.is_nullable
                    FROM information_schema.tables t
                    JOIN information_schema.columns c 
                        ON t.table_name = c.table_name 
                        AND t.table_schema = c.table_schema
                    WHERE t.table_schema = 'public'
                    AND t.table_type = 'BASE TABLE'
                    AND t.table_name IN ({table_list})
                    ORDER BY t.table_name, c.ordinal_position
                    """
                )
                rows = cursor.fetchall()

                # Group by table
                tables_dict = {}
                for table_name, col_name, data_type, is_nullable in rows:
                    if table_name not in tables_dict:
                        tables_dict[table_name] = []
                    nullable = "NULL" if is_nullable == "YES" else "NOT NULL"
                    tables_dict[table_name].append(f"    {col_name} {data_type} {nullable}")

                # Build schema string
                schema_info = []
                for table_name, columns in tables_dict.items():
                    table_schema = f"Table: {table_name}\nColumns:\n" + "\n".join(columns)
                    schema_info.append(table_schema)

                # Add table relationships
                relationships = """
Table Relationships:
- All tags_telemetry_* tables have a foreign key "tag_id" that references "tags"."id"
- To query tag data: JOIN tags_telemetry_* tables with tags table ON tags.id = tags_telemetry_*.tag_id
- The "tags" table has a "name" column that stores the tag path (e.g., 'MCP_PLC/AI/CLEARWELL_1')
- The telemetry tables store time-series data with "timestamp" and "value" columns
"""
                schema_info.append(relationships)

                log.info(f"Schema loaded: {len(tables_dict)} tables, {len(rows)} columns total")

                cursor.close()
                self._return_connection(conn)

                # Cache the schema
                DatabaseManager._schema_cache = "\n\n".join(schema_info)
                DatabaseManager._schema_cache_initialized = True

                return DatabaseManager._schema_cache
                
            except Exception as e:
                last_error = e
                error_str = str(e).lower()
                
                is_connection_error = any(err in error_str for err in [
                    'ssl', 'connection', 'eof', 'timeout', 'closed', 'broken pipe'
                ])
                
                if conn:
                    self._return_connection(conn, close=True)
                
                if is_connection_error and attempt < max_retries - 1:
                    log.warning(f"Connection error fetching schema on attempt {attempt + 1}, retrying: {e}")
                    self._init_connection_pool()
                    time.sleep(0.5)
                    continue
                else:
                    break
        
        log.error(f"Error fetching schema after {max_retries} attempts: {str(last_error)}")
        raise Exception(f"Error fetching schema: {str(last_error)}")

    def execute_query(self, query: str, max_retries: int = 2) -> List[Any]:
        """Execute SQL query on TimescaleDB and return results with retry logic."""
        last_error = None
        
        for attempt in range(max_retries):
            conn = None
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                cursor.execute(query)
                results = cursor.fetchall()
                log.info(f"Query returned {len(results)} rows")
                cursor.close()
                self._return_connection(conn)
                return results
            except Exception as e:
                last_error = e
                error_str = str(e).lower()
                
                # Check if it's a connection/SSL error that warrants a retry
                is_connection_error = any(err in error_str for err in [
                    'ssl', 'connection', 'eof', 'timeout', 'closed', 'broken pipe'
                ])
                
                if conn:
                    self._return_connection(conn, close=True)
                
                if is_connection_error and attempt < max_retries - 1:
                    log.warning(f"Connection error on attempt {attempt + 1}, retrying: {e}")
                    # Reinitialize pool for next attempt
                    self._init_connection_pool()
                    time.sleep(0.5)
                    continue
                else:
                    break
        
        log.error(f"Error executing query after {max_retries} attempts: {str(last_error)}")
        raise Exception(f"Error executing query: {str(last_error)}")

    def execute_query_with_columns(self, query: str, max_retries: int = 2) -> Tuple[List[str], List[Any]]:
        """
        Execute SQL query and return both column names and results with retry logic.
        
        Returns:
            Tuple of (column_names, results)
            - column_names: List of column names from the query
            - results: List of row tuples
        """
        last_error = None
        
        for attempt in range(max_retries):
            conn = None
            try:
                conn = self._get_connection()
                cursor = conn.cursor()
                cursor.execute(query)

                # Get column names from cursor description
                column_names = [desc[0] for desc in cursor.description]

                results = cursor.fetchall()
                log.info(f"Query returned {len(results)} rows with columns: {column_names}")

                cursor.close()
                self._return_connection(conn)

                return column_names, results
            except Exception as e:
                last_error = e
                error_str = str(e).lower()
                
                # Check if it's a connection/SSL error that warrants a retry
                is_connection_error = any(err in error_str for err in [
                    'ssl', 'connection', 'eof', 'timeout', 'closed', 'broken pipe'
                ])
                
                if conn:
                    self._return_connection(conn, close=True)
                
                if is_connection_error and attempt < max_retries - 1:
                    log.warning(f"Connection error on attempt {attempt + 1}, retrying: {e}")
                    # Reinitialize pool for next attempt
                    self._init_connection_pool()
                    time.sleep(0.5)
                    continue
                else:
                    break
        
        log.error(f"Error executing query after {max_retries} attempts: {str(last_error)}")
        raise Exception(f"Error executing query: {str(last_error)}")

    @classmethod
    def clear_cache(cls):
        """Clear the schema cache (useful for testing or schema changes)."""
        cls._schema_cache = None
        cls._schema_cache_initialized = False
        log.info("Schema cache cleared")

    @classmethod
    def close_pool(cls):
        """Close all connections in the pool."""
        if cls._connection_pool is not None:
            cls._connection_pool.closeall()
            cls._connection_pool = None
            log.info("Connection pool closed")
