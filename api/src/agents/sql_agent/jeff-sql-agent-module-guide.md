# SQL Agent Beginner's Guide

## Table of Contents
1. [What is the SQL Agent?](#what-is-the-sql-agent)
2. [System Architecture Overview](#system-architecture-overview)
3. [Module Breakdown](#module-breakdown)
4. [Complete Workflow](#complete-workflow)
5. [How Components Interact](#how-components-interact)
6. [Key Concepts Explained](#key-concepts-explained)

---

## What is the SQL Agent?

The SQL Agent is an intelligent system that:
- Understands natural language questions from users
- Discovers what tables and data exist in a database
- Generates SQL queries to answer those questions
- Executes the queries safely
- Analyzes the results and provides human-readable answers

Think of it as a smart assistant that can talk to databases for you, without you needing to know SQL.

---

## System Architecture Overview

The SQL Agent is built from 5 main modules that work together:

```
┌─────────────────────────────────────────────────────────┐
│                    SQL Agent System                      │
├─────────────────────────────────────────────────────────┤
│                                                           │
│  ┌──────────────┐    ┌──────────────┐    ┌────────────┐ │
│  │   config.py  │───▶│ sql_agent.py │◀───│ signatures │ │
│  │              │    │              │    │    .py     │ │
│  │ Loads config │    │ Main workflow│    │ Creates    │ │
│  │ from JSON    │    │ orchestrator │    │ LLM prompts│ │
│  └──────┬───────┘    └──────┬───────┘    └────────────┘ │
│         │                   │                            │
│         │                   │                            │
│         ▼                   ▼                            │
│  ┌──────────────┐    ┌──────────────┐                  │
│  │database_tools│    │ schema_utils │                  │
│  │     .py      │    │     .py      │                  │
│  │              │    │              │                  │
│  │ DB connection│    │ Schema data  │                  │
│  │ & operations │    │ structures   │                  │
│  └──────────────┘    └──────────────┘                  │
│                                                           │
└─────────────────────────────────────────────────────────┘
```

---

## Module Breakdown

### 1. `__init__.py` - The Public Interface

**Purpose**: Makes specific functions and classes available to other parts of the system.

**What it does**:
- Exports the main classes and functions that other code can import
- Acts like a "menu" showing what's available from this module

**Key exports**:
- `get_sql_agent_config()` - Get configuration loader
- `SQLAgent` - The main agent class (imported from sql_agent.py)
- `DatabaseManager`, `SQLTools` - Database utilities
- `SQLSignatureFactory` - Creates LLM prompts

**Example usage**:
```python
from src.agents.sql_agent import SQLAgent, get_sql_agent_config
```

---

### 2. `config.py` - Configuration Management

**Purpose**: Loads and manages all configuration settings for the SQL Agent.

#### Key Classes:

##### `SQLAgentConfigLoader` (Main Class)
**What it does**:
- Reads configuration from `sql-agent-config.json`
- Parses database connection strings
- Loads use case configurations
- Handles environment variable substitution

**Key Methods**:

1. **`__init__(config_path, connection_string)`**
   - Initializes the config loader
   - Sets up paths and connection info

2. **`load_config()` → `SQLAgentConfig`**
   - Reads the JSON config file
   - Substitutes environment variables (like `${DB_PASSWORD}`)
   - Parses into structured objects
   - Returns a complete configuration object

3. **`get_current_use_case()` → `UseCaseConfig`**
   - Returns the active use case configuration
   - Contains domain-specific context, examples, and rules

4. **`get_primary_database()` → `DatabaseConfig`**
   - Returns connection details for the main database
   - Includes host, port, database name, credentials

5. **`get_safety_config()` → `dict`**
   - Returns safety rules (allowed operations, prohibited keywords)
   - Used to validate SQL queries before execution

6. **`get_query_limits()` → `dict`**
   - Returns limits for query results (max rows, default limit)
   - Prevents accidentally returning millions of rows

7. **`get_caching_config()` → `dict`**
   - Returns caching settings (enabled/disabled, TTL)
   - Controls how long schema discovery results are cached

**Helper Functions**:

- **`parse_connection_string(connection_string)` → `dict`**
  - Parses PostgreSQL connection strings like `postgresql://user:pass@host:port/db`
  - Extracts individual components (host, port, database, user, password)

- **`get_sql_agent_config()` → `SQLAgentConfigLoader`**
  - Global function to get the config loader (creates singleton if needed)
  - Ensures only one config loader exists in memory

- **`reload_sql_agent_config()` → `SQLAgentConfigLoader`**
  - Reloads configuration from disk
  - Useful when config file changes during runtime

#### Data Classes:

##### `DatabaseConfig`
Stores database connection information:
- `name`: Human-readable name
- `host`: Database server address
- `port`: Port number (default 5432 for PostgreSQL)
- `database`: Database name
- `user`: Username
- `password`: Password
- `type`: Database type (e.g., "postgresql")
- `enabled`: Whether this database is active

##### `UseCaseConfig`
Stores use case-specific configuration:
- `name`: Use case name
- `description`: What this use case is for
- `system_purpose`: High-level purpose statement
- `primary_data_sources`: List of main data sources
- `data_source_description`: How data is organized
- `schema_context`: Explanation of table relationships
- `query_examples`: Example questions/queries
- `result_analysis_context`: How to interpret results
- `domain_knowledge`: Optional business rules (loaded from external files)
- `table_filtering`: Patterns to include/exclude tables

##### `SQLAgentConfig`
Top-level configuration container:
- `use_case`: Current use case name
- `use_cases`: Dictionary of all use case configs
- `databases`: Dictionary of all database configs
- `query_limits`: Query result limits
- `safety`: Safety rules
- `caching`: Caching configuration

**How it works**:
1. Reads `sql-agent-config.json` from disk
2. Replaces environment variables (e.g., `${DB_PASSWORD}` → actual password)
3. Parses JSON into structured Python objects
4. Validates configuration
5. Returns ready-to-use config objects

---

### 3. `database_tools.py` - Database Operations

**Purpose**: Handles all direct database interactions (connections, queries, schema discovery).

#### Module-Level Caching:

**`_schema_cache`** (Global Dictionary)
- Stores discovered database schemas
- Key: MD5 hash of database connection details
- Value: Tuple of (schema_data, timestamp)
- Prevents repeated expensive schema discovery queries

**Helper Functions**:

1. **`_get_cache_key(db_config)` → `str`**
   - Creates unique cache key from database connection details
   - Uses MD5 hash of `host:port:database:user`
   - Ensures different databases have different cache entries

2. **`_is_cache_valid(timestamp, ttl)` → `bool`**
   - Checks if cached data is still fresh
   - Compares current time with cache timestamp + TTL
   - Returns `True` if cache is still valid

3. **`clear_schema_cache(db_config=None)` → `None`**
   - Clears schema cache
   - If `db_config` provided: clears only that database's cache
   - If `None`: clears all cached schemas

4. **`get_cache_stats()` → `dict`**
   - Returns cache statistics for monitoring
   - Shows total entries, valid entries, expired entries
   - Useful for debugging and performance monitoring

#### Classes:

##### `DatabaseManager`
**Purpose**: Manages database connections and connection pools.

**What it does**:
- Creates and maintains database connection pools
- Handles connection lifecycle (setup, cleanup)
- Provides session makers for executing queries

**Key Methods**:

1. **`__init__(config_loader)`**
   - Takes a `SQLAgentConfigLoader` instance
   - Calls `_setup_connections()` to initialize connections

2. **`_setup_connections()`**
   - Gets primary database config from config loader
   - Creates SQLAlchemy async engine with connection pooling
   - Creates session maker for async database sessions
   - Stores engine and session maker in dictionaries
   - Handles errors and logs connection status

3. **`get_primary_session_maker()` → `sessionmaker`**
   - Returns the session maker for the primary database
   - Used by `SQLTools` to create database sessions

4. **`close_connections()`**
   - Closes all database connections
   - Called during application shutdown
   - Prevents connection leaks

**Connection Pooling**:
- `pool_size=5`: Maintains 5 persistent connections
- `max_overflow=10`: Can create up to 10 additional connections if needed
- `pool_pre_ping=True`: Checks connections are alive before using
- `pool_recycle=3600`: Recycles connections after 1 hour

##### `SQLTools`
**Purpose**: Provides high-level database operations as tools for the agent.

**What it does**:
- Discovers database schema (tables, columns, relationships)
- Executes SQL queries safely
- Applies query limits and safety checks
- Uses caching to avoid repeated schema discovery

**Key Methods**:

1. **`__init__(database_manager, config_loader)`**
   - Stores references to database manager and config loader
   - Loads safety config and query limits
   - Gets table filtering configuration from use case

2. **`get_database_schema()` → `str` (JSON)**
   - **Main schema discovery method**
   - Checks cache first (if enabled)
   - If cache miss/expired: queries database for schema
   - Queries three information_schema views:
     - `tables`: All tables in the database
     - `columns`: All columns with data types, nullability, etc.
     - `table_constraints` + joins: Foreign key relationships
   - Applies table filtering (include/exclude patterns)
   - Groups columns by table
   - Adds foreign key relationships to each table
   - Caches result (if caching enabled)
   - Returns JSON string with complete schema

   **Query Structure**:
   ```sql
   -- Gets all tables
   SELECT table_name, table_type
   FROM information_schema.tables
   WHERE table_schema = 'public' AND [table_filter_clause]
   
   -- Gets all columns
   SELECT table_name, column_name, data_type, ...
   FROM information_schema.columns
   WHERE table_schema = 'public' AND [table_filter_clause]
   
   -- Gets foreign keys
   SELECT tc.table_name, kcu.column_name, 
          ccu.table_name AS foreign_table_name, ...
   FROM information_schema.table_constraints AS tc
   JOIN information_schema.key_column_usage AS kcu ...
   WHERE tc.constraint_type = 'FOREIGN KEY' AND [table_filter_clause]
   ```

3. **`get_table_sample_data(table_name, limit=3)` → `str` (JSON)**
   - Gets sample rows from a specific table
   - Validates table name (basic SQL injection protection)
   - Checks table exists before querying
   - Returns JSON with columns and sample data
   - Useful for understanding data structure and values

4. **`execute_sql_query(query)` → `str` (JSON)**
   - **Executes a SQL SELECT query**
   - Applies query limits (adds LIMIT if needed)
   - Sets query timeout (from safety config)
   - Executes query using async session
   - Converts results to list of dictionaries
   - Handles non-serializable types (converts to strings)
   - Returns JSON with results, row count, columns
   - Handles timeouts and errors gracefully

5. **`_validate_query_safety(query)` → `dict`**
   - Validates query meets safety requirements
   - Checks query starts with allowed operation (SELECT)
   - Checks for prohibited keywords (DROP, DELETE, etc.)
   - Returns `{"valid": bool, "error": str}`

6. **`_apply_query_limits(query)` → `str`**
   - Applies query result limits
   - If query has LIMIT: validates it doesn't exceed max
   - If no LIMIT and `requireLimitClause` is true: adds default limit
   - Prevents accidentally returning millions of rows

**How it works**:
1. Uses `DatabaseManager` to get database sessions
2. Queries PostgreSQL `information_schema` for metadata
3. Applies table filtering from use case config
4. Caches results to avoid repeated queries
5. Returns structured JSON data

---

### 4. `schema_utils.py` - Schema Data Structures

**Purpose**: Defines data structures for schema information and provides utility functions.

#### Data Classes:

##### `TableInfo`
Represents information about a single database table:
- `name`: Table name (e.g., "tags", "telemetry_data")
- `description`: Human-readable description of what the table contains
- `table_schema`: Raw schema dictionary with columns, types, foreign keys

**Example**:
```python
TableInfo(
    name="tags",
    description="Contains metadata about sensors and equipment",
    table_schema={
        "type": "BASE TABLE",
        "columns": [
            {"name": "tag_id", "data_type": "integer", ...},
            {"name": "tag_name", "data_type": "varchar", ...}
        ],
        "foreign_keys": [...]
    }
)
```

##### `DatabaseSchemaInfo`
Comprehensive schema information for SQL generation:
- `summary`: High-level overview of the database
- `recommendations`: Guidance on how to query the data
- `tables`: List of `TableInfo` objects for relevant tables

**Example**:
```python
DatabaseSchemaInfo(
    summary="Database contains sensor telemetry and metadata",
    recommendations="Join tags table with telemetry tables using tag_id",
    tables=[
        TableInfo(name="tags", description="...", ...),
        TableInfo(name="telemetry_floats", description="...", ...)
    ]
)
```

#### Utility Classes:

##### `SchemaExtractor`
Utility for storing and extracting schema information from text.

**Class Methods**:

1. **`create_structured_schema_storage(schema_info)` → `str`**
   - Wraps schema info in structured format with markers
   - Uses markers: `<!--SCHEMA_JSON_START-->` and `<!--SCHEMA_JSON_END-->`
   - Allows reliable extraction from LLM responses
   - Returns formatted string with embedded JSON

#### Utility Functions:

1. **`get_schema_from_context_or_cache(context, logger)` → `str | None`**
   - Tries to find schema data from:
     1. Current session step results (if SQL agent ran before in this session)
     2. Module-level cache (from previous sessions)
   - Returns JSON string if found, `None` otherwise
   - Avoids redundant schema discovery

2. **`convert_glob_to_sql_like(pattern)` → `str`**
   - Converts glob patterns to SQL LIKE patterns
   - `*` → `%` (matches any sequence)
   - `?` → `_` (matches single character)
   - Example: `"sqlth_data_*"` → `"sqlth_data_%"`

3. **`generate_table_filter_sql(table_filtering_config)` → `str`**
   - **Generates SQL WHERE clause for table filtering**
   - Takes config with `includePatterns` and/or `excludePatterns`
   - Converts glob patterns to SQL LIKE patterns
   - Builds WHERE clause with AND/OR conditions
   - Returns SQL clause to append to table discovery queries

   **Logic**:
   - If `includePatterns`: Only tables matching patterns are included
   - If `excludePatterns`: Tables matching patterns are excluded
   - Both can be used together (include first, then exclude)
   - Returns empty string if no filtering configured

   **Example**:
   ```python
   config = {
       "includePatterns": ["sqlth_data_*"],
       "excludePatterns": ["sqlth_data_2025_06"]
   }
   # Returns: " AND (table_name LIKE 'sqlth_data_%') AND (table_name NOT LIKE 'sqlth_data_2025_06')"
   ```

**How it works**:
- Provides structured data models for schema information
- Enables schema caching and reuse across sessions
- Supports table filtering through SQL pattern matching

---

### 5. `signatures.py` - LLM Prompt Generation

**Purpose**: Creates dynamic DSPy signatures (prompts) for the LLM based on use case configuration.

#### What are DSPy Signatures?

DSPy signatures define the input/output structure for LLM calls. They're like function signatures but for AI models:
- **Input fields**: What information the LLM receives
- **Output fields**: What the LLM should produce
- **Docstring**: Instructions for the LLM on how to process inputs and generate outputs

#### Classes:

##### `SQLSignatureFactory`
Factory class that creates DSPy signatures dynamically based on use case configuration.

**Static Methods**:

1. **`create_sql_query_signature(use_case)` → `type[dspy.Signature]`**
   - **Creates signature for SQL query generation**
   - Builds docstring dynamically with:
     - Use case description
     - System purpose
     - Primary data sources
     - Schema context
     - Domain knowledge (if available)
     - Query examples
   - Defines input fields:
     - `current_date`: Today's date/time
     - `question`: User's question
     - `retrieved_facts`: Facts from fact system (optional)
     - `schema_info`: `DatabaseSchemaInfo` object with relevant tables
   - Defines output fields:
     - `reasoning`: Step-by-step reasoning
     - `sql_query`: The SQL query to execute
     - `explanation`: Human-readable explanation
   - Returns a dynamically created `dspy.Signature` class

   **Example docstring**:
   ```
   Generate SQL queries to answer user questions about water treatment data.
   
   SYSTEM PURPOSE: Analyze water treatment plant sensor data
   
   PRIMARY DATA SOURCES:
   - tags: Sensor metadata
   - telemetry_floats: Float sensor readings
   
   SCHEMA CONTEXT: Tags table contains metadata, join by tag_id
   
   QUERY EXAMPLES:
   - What is the pH of equipment X?
   - Show me flow rates for the last 24 hours
   ```

2. **`create_sql_result_analysis_signature(use_case)` → `type[dspy.Signature]`**
   - **Creates signature for analyzing SQL query results**
   - Builds docstring with use case context
   - Defines input fields:
     - `original_question`: User's original question
     - `sql_query`: The SQL query that was executed
     - `query_results`: JSON string of query results
     - `use_case_context`: Context about the use case
   - Defines output fields:
     - `analysis`: Analysis of results focusing on use case context
     - `answer`: Clear, concise answer to user's question
   - Returns dynamically created signature class

3. **`create_schema_analysis_signature(use_case)` → `type[dspy.Signature]`**
   - **Creates signature for analyzing database schema**
   - Builds docstring with schema context
   - Defines input fields:
     - `raw_schema`: Raw database schema JSON
     - `question_context`: What the user is asking
   - Defines output fields:
     - `relevant_tables`: Descriptions of tables relevant to the question
     - `schema_summary`: Summary of database structure
     - `recommendations`: Recommendations for querying the data
   - Returns dynamically created signature class

#### Functions:

**`get_signatures_for_use_case(use_case)` → `tuple`**
- Gets all three signatures for a use case
- Returns tuple: `(query_sig, analysis_sig, schema_sig)`
- Used by `SQLAgent` during initialization

**How it works**:
1. Takes `UseCaseConfig` object
2. Extracts configuration values (description, examples, context, etc.)
3. Builds docstrings dynamically with all context
4. Creates DSPy Signature classes with proper input/output fields
5. Returns signature classes ready to use with DSPy ChainOfThought

**Why dynamic?**
- Different use cases need different instructions
- Domain knowledge varies by use case
- Query examples are use case-specific
- Allows one codebase to handle multiple domains

---

### 6. `sql_agent.py` - Main Agent Workflow

**Purpose**: The main orchestrator that coordinates all other modules to answer user questions.

#### Classes:

##### `SQLQueryFixSignature`
DSPy signature for fixing failed SQL queries.

**Input fields**:
- `current_date`: Today's date/time
- `original_question`: User's original question
- `failed_query`: The SQL query that failed
- `error_details`: Details about the SQL error
- `schema_info`: Database schema information

**Output fields**:
- `error_analysis`: Analysis of what went wrong
- `corrected_query`: Fixed SQL query
- `fix_explanation`: Explanation of what was changed

##### `SQLAgent` (Main Class)
**Purpose**: Unified SQL agent that handles the complete workflow from question to answer.

**Inheritance**: Extends `DSPyAgentBase` (provides common agent functionality)

**Key Methods**:

1. **`__init__()`**
   - **Initialization - sets up all components**
   - Calls `super().__init__()` to initialize base class
   - Loads configuration:
     - Gets config loader with connection string
     - Gets current use case configuration
   - Initializes database tools:
     - Creates `DatabaseManager` instance
     - Creates `SQLTools` instance
   - Initializes LLM:
     - Creates DSPy language model with model ID, max tokens, temperature
     - Enables caching if configured
   - Gets signatures for use case:
     - Gets query, analysis, and schema signatures
   - Initializes workflow stages:
     - `schema_analyzer`: ChainOfThought with schema signature
     - `query_generator`: ChainOfThought with query signature
     - `query_fixer`: ChainOfThought with fix signature
     - `result_analyzer`: ChainOfThought with analysis signature

2. **`aforward(context)` → `AgentPrediction`**
   - **Main workflow method - called by planner**
   - Executes 4-stage workflow:
     
     **Stage 1: Schema Discovery**
     - Calls `_handle_schema_discovery(context)`
     - Gets or discovers database schema
     - Analyzes schema for relevance to question
     - Returns `DatabaseSchemaInfo` object
     - If fails: returns error prediction
     
     **Stage 2: Query Generation**
     - Uses `query_generator` (ChainOfThought) with:
       - Current date
       - User's question
       - Retrieved facts (if any)
       - Schema info from Stage 1
     - Gets SQL query, reasoning, and explanation
     - Validates query is not empty
     - If empty: returns error prediction
     
     **Stage 3: Query Execution with Retry Logic**
     - Executes query using `sql_tools.execute_sql_query()`
     - If query fails:
       - Uses `query_fixer` to analyze error and generate fix
       - Retries with corrected query
       - Logs attempt details
     - Currently: 1 attempt (can be increased)
     - If all attempts fail: returns error prediction
     
     **Stage 4: Result Analysis**
     - Formats query results as JSON
     - Uses `result_analyzer` (ChainOfThought) with:
       - Original question
       - Executed SQL query
       - Query results
       - Use case context
     - Gets analysis and human-readable answer
     - Returns success prediction with:
       - Answer
       - SQL query
       - Query results
       - Reasoning
       - Schema info
       - Summary

3. **`_handle_schema_discovery(context)` → `DatabaseSchemaInfo | None`**
   - **Schema discovery with caching**
   - First: Checks if schema already discovered in current session
     - Loops through `context.step_results`
     - Looks for previous SQL agent results with schema info
     - If found: converts back to `DatabaseSchemaInfo` and returns
   - If not found: Discovers schema
     - Calls `sql_tools.get_database_schema()` to get raw schema
     - Parses JSON response
     - Uses `schema_analyzer` (ChainOfThought) to analyze:
       - Raw schema JSON
       - User's question context
     - Extracts from analysis:
       - `relevant_tables`: Which tables are relevant
       - `recommendations`: How to query the data
       - `schema_summary`: Summary of database
     - Parses table information from `relevant_tables` string
     - Builds `TableInfo` objects for each relevant table
     - Creates `DatabaseSchemaInfo` object
     - Returns comprehensive schema info
   - If error: returns `None`

4. **`_parse_table_information(relevant_tables, available_tables)` → `dict[str, str]`**
   - **Parses table names and descriptions from LLM output**
   - Takes LLM's text description of relevant tables
   - Extracts table names that actually exist in database
   - Maps table names to their descriptions
   - Handles various formats (bullet points, colons, etc.)
   - Has fallback logic if parsing fails
   - Returns dictionary: `{table_name: description}`

**Workflow Summary**:
```
User Question
    ↓
[Stage 1] Discover & Analyze Schema
    ↓
[Stage 2] Generate SQL Query
    ↓
[Stage 3] Execute Query (with retry if needed)
    ↓
[Stage 4] Analyze Results & Generate Answer
    ↓
Return Answer to User
```

**How it works**:
1. Receives context from planner with user's question
2. Discovers database schema (with caching)
3. Uses LLM to generate SQL query based on schema and question
4. Executes query safely
5. If query fails: uses LLM to fix it and retries
6. Uses LLM to analyze results and generate human-readable answer
7. Returns structured prediction with answer and metadata

---

## Complete Workflow

Here's the complete end-to-end flow when a user asks a question:

### Step-by-Step Flow

```
1. USER ASKS QUESTION
   "What is the pH of equipment X?"
   ↓
2. PLANNER RECEIVES QUESTION
   - Planner (in planner/planner.py) receives question
   - Decides to use SQL agent
   - Creates SQLAgent instance
   ↓
3. SQL AGENT INITIALIZATION
   sql_agent.py: __init__()
   ├─> config.py: get_sql_agent_config()
   │   └─> Loads sql-agent-config.json
   │       └─> Parses use case, databases, safety, limits
   ├─> database_tools.py: DatabaseManager()
   │   └─> Sets up database connection pool
   ├─> database_tools.py: SQLTools()
   │   └─> Stores references to manager and config
   ├─> signatures.py: get_signatures_for_use_case()
   │   └─> Creates query, analysis, and schema signatures
   └─> Initializes 4 ChainOfThought modules
   ↓
4. SCHEMA DISCOVERY (Stage 1)
   sql_agent.py: _handle_schema_discovery()
   ├─> Checks if schema in current session cache
   │   └─> If found: return cached schema
   └─> If not found:
       ├─> database_tools.py: SQLTools.get_database_schema()
       │   ├─> Checks module-level cache
       │   │   └─> If valid: return cached schema
       │   └─> If cache miss:
       │       ├─> Queries information_schema.tables
       │       ├─> Queries information_schema.columns
       │       ├─> Queries information_schema for foreign keys
       │       ├─> schema_utils.py: generate_table_filter_sql()
       │       │   └─> Applies include/exclude patterns
       │       ├─> Groups columns by table
       │       ├─> Adds foreign key relationships
       │       └─> Caches result
       ├─> Uses schema_analyzer (LLM) to analyze:
       │   ├─> Input: raw schema JSON + question
       │   └─> Output: relevant_tables, summary, recommendations
       ├─> sql_agent.py: _parse_table_information()
       │   └─> Extracts table names and descriptions
       └─> Creates DatabaseSchemaInfo object
   ↓
5. QUERY GENERATION (Stage 2)
   sql_agent.py: aforward() - Stage 2
   ├─> Uses query_generator (ChainOfThought)
   │   ├─> Input:
   │   │   ├─> current_date
   │   │   ├─> question: "What is the pH of equipment X?"
   │   │   ├─> retrieved_facts (if any)
   │   │   └─> schema_info: DatabaseSchemaInfo
   │   └─> Output:
   │       ├─> reasoning: "Need to join tags and telemetry tables..."
   │       ├─> sql_query: "SELECT ... FROM tags JOIN ..."
   │       └─> explanation: "This query finds pH readings..."
   └─> Validates query is not empty
   ↓
6. QUERY EXECUTION (Stage 3)
   sql_agent.py: aforward() - Stage 3
   ├─> database_tools.py: SQLTools.execute_sql_query()
   │   ├─> _apply_query_limits() - Adds LIMIT if needed
   │   ├─> Creates database session
   │   ├─> Executes query with timeout
   │   ├─> Converts results to list of dicts
   │   └─> Returns JSON with results
   ├─> If query fails:
   │   ├─> Uses query_fixer (LLM) to analyze error
   │   │   ├─> Input: failed query, error details, schema
   │   │   └─> Output: corrected_query, error_analysis
   │   └─> Retries with corrected query
   └─> If all attempts fail: return error prediction
   ↓
7. RESULT ANALYSIS (Stage 4)
   sql_agent.py: aforward() - Stage 4
   ├─> Formats query results as JSON
   ├─> Uses result_analyzer (ChainOfThought)
   │   ├─> Input:
   │   │   ├─> original_question
   │   │   ├─> sql_query
   │   │   ├─> query_results (JSON)
   │   │   └─> use_case_context
   │   └─> Output:
   │       ├─> analysis: "The pH readings show..."
   │       └─> answer: "The pH of equipment X is 7.2..."
   └─> Creates AgentPrediction with:
       ├─> success: True
       ├─> agent_answer: Human-readable answer
       ├─> sql_query: The SQL that was executed
       ├─> query_results: Raw data
       ├─> reasoning: Analysis reasoning
       └─> schema_info: Schema used
   ↓
8. RETURN TO PLANNER
   - Planner receives AgentPrediction
   - Planner may continue with more steps or return to user
   ↓
9. USER RECEIVES ANSWER
   "The pH of equipment X is 7.2, which is within normal range..."
```

---

## How Components Interact

### Interaction Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                        Planner                                │
│  (Decides to use SQL agent, creates SQLAgent instance)      │
└───────────────────────┬─────────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│                    SQLAgent (sql_agent.py)                   │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ aforward(context) - Main workflow orchestrator         │  │
│  └───────────────────────────────────────────────────────┘  │
└───────┬───────────────┬───────────────┬─────────────────────┘
        │               │               │
        │               │               │
        ▼               ▼               ▼
┌──────────────┐ ┌──────────────┐ ┌──────────────┐
│   config.py  │ │database_tools│ │ signatures.py│
│              │ │     .py      │ │              │
│              │ │              │ │              │
│ Loads config │ │ DB operations│ │ Creates LLM  │
│ from JSON    │ │ & schema     │ │ prompts      │
│              │ │ discovery    │ │              │
└──────┬───────┘ └──────┬────────┘ └──────┬───────┘
       │                │                 │
       │                │                 │
       └────────────────┴─────────────────┘
                        │
                        ▼
              ┌─────────────────┐
              │ schema_utils.py │
              │                 │
              │ Schema data     │
              │ structures      │
              └─────────────────┘
```

### Data Flow

1. **Configuration Flow**:
   ```
   sql-agent-config.json
       ↓
   config.py: SQLAgentConfigLoader.load_config()
       ↓
   SQLAgentConfig object
       ↓
   SQLAgent.__init__() uses config
   ```

2. **Schema Discovery Flow**:
   ```
   SQLAgent._handle_schema_discovery()
       ↓
   SQLTools.get_database_schema()
       ↓
   DatabaseManager.get_primary_session_maker()
       ↓
   Queries information_schema
       ↓
   schema_utils.generate_table_filter_sql() (applies filtering)
       ↓
   Returns JSON schema
       ↓
   schema_analyzer (LLM) analyzes schema
       ↓
   Creates DatabaseSchemaInfo object
   ```

3. **Query Generation Flow**:
   ```
   SQLAgent.aforward() - Stage 2
       ↓
   query_generator (ChainOfThought with signature from signatures.py)
       ↓
   LLM receives: question + schema_info + use_case context
       ↓
   LLM generates: sql_query + reasoning + explanation
   ```

4. **Query Execution Flow**:
   ```
   SQLAgent.aforward() - Stage 3
       ↓
   SQLTools.execute_sql_query()
       ↓
   SQLTools._apply_query_limits() (adds LIMIT if needed)
       ↓
   DatabaseManager.get_primary_session_maker()
       ↓
   Executes query on database
       ↓
   Returns JSON results
   ```

5. **Result Analysis Flow**:
   ```
   SQLAgent.aforward() - Stage 4
       ↓
   result_analyzer (ChainOfThought with signature from signatures.py)
       ↓
   LLM receives: question + sql_query + results + use_case context
       ↓
   LLM generates: analysis + answer
   ```

---

## Key Concepts Explained

### 1. DSPy and ChainOfThought

**DSPy** is a framework for building LLM applications. It provides:
- **Signatures**: Define input/output structure for LLM calls
- **ChainOfThought**: A module that uses a signature to make LLM calls with reasoning
- **Context Management**: Handles LLM configuration and usage tracking

**ChainOfThought** is a DSPy module that:
- Takes a signature (defines what to ask the LLM)
- Makes a call to the LLM with the signature's inputs
- Returns outputs matching the signature's output fields
- Can include reasoning/thinking in the response

**Example**:
```python
# Define signature
class MySignature(dspy.Signature):
    question: str = dspy.InputField()
    answer: str = dspy.OutputField()

# Create ChainOfThought module
my_module = dspy.ChainOfThought(MySignature)

# Use it
result = await my_module.acall(question="What is 2+2?")
print(result.answer)  # "4"
```

### 2. Caching Strategy

The SQL Agent uses **two levels of caching**:

**Level 1: Module-Level Cache** (`database_tools.py`)
- Caches raw schema discovery results
- Key: MD5 hash of database connection details
- TTL: Configurable (default 1 hour)
- Purpose: Avoid repeated expensive schema queries

**Level 2: Session-Level Cache** (`sql_agent.py`)
- Caches analyzed schema info in current planning session
- Stored in `context.step_results`
- Purpose: Reuse schema across multiple SQL queries in same session

**Why cache?**
- Schema discovery queries are expensive (multiple information_schema queries)
- Schema rarely changes during a session
- Improves response time significantly

### 3. Table Filtering

**Purpose**: Reduce noise from irrelevant tables in large databases.

**How it works**:
1. Use case config defines `tableFiltering`:
   ```json
   {
     "includePatterns": ["sqlth_data_*"],
     "excludePatterns": ["sqlth_data_2025_06"]
   }
   ```
2. `schema_utils.generate_table_filter_sql()` converts patterns to SQL:
   - `"sqlth_data_*"` → `"table_name LIKE 'sqlth_data_%'"`
   - `"sqlth_data_2025_06"` → `"table_name NOT LIKE 'sqlth_data_2025_06'"`
3. SQL clause appended to schema discovery queries:
   ```sql
   WHERE table_schema = 'public' 
     AND (table_name LIKE 'sqlth_data_%')
     AND (table_name NOT LIKE 'sqlth_data_2025_06')
   ```

**Benefits**:
- Faster schema discovery (fewer tables to process)
- Less noise for LLM (only relevant tables)
- Better query generation (LLM focuses on right tables)

### 4. Safety and Limits

**Safety Checks** (`database_tools.py: _validate_query_safety`):
- Only allows SELECT queries (read-only)
- Prohibits dangerous keywords (DROP, DELETE, TRUNCATE, etc.)
- Prevents SQL injection through query validation

**Query Limits** (`database_tools.py: _apply_query_limits`):
- Default limit: Configurable (e.g., 1000 rows)
- Max limit: Configurable (e.g., 10000 rows)
- Auto-adds LIMIT if query doesn't have one (if `requireLimitClause` is true)
- Prevents accidentally returning millions of rows

**Timeouts**:
- Query execution timeout: Configurable (default 30 seconds)
- Prevents long-running queries from hanging

### 5. Error Handling and Retry Logic

**Query Execution Retry**:
1. Execute query
2. If fails: Use `query_fixer` LLM to analyze error
3. Generate corrected query
4. Retry with corrected query
5. Log all attempts

**Error Types Handled**:
- SQL syntax errors
- Table/column not found errors
- Type mismatch errors
- Timeout errors
- Connection errors

**Current Behavior**: 1 attempt (can be increased by changing `max_attempts` in `aforward()`)

### 6. Use Case Configuration

**Purpose**: Allows one codebase to handle multiple domains/use cases.

**What's in a use case**:
- `description`: What this use case is for
- `system_purpose`: High-level purpose statement
- `schema_context`: Explanation of table relationships
- `query_examples`: Example questions/queries
- `result_analysis_context`: How to interpret results
- `domain_knowledge`: Optional business rules
- `table_filtering`: Which tables to include/exclude

**How it's used**:
- Injected into LLM prompts via signatures
- Guides LLM to generate domain-appropriate queries
- Helps LLM interpret results correctly

**Example**: A "water treatment" use case would have:
- Schema context: "Tags table has sensor metadata, join by tag_id"
- Query examples: "What is the pH of equipment X?"
- Result analysis: "Focus on sensor readings and equipment status"

### 7. AgentPrediction

**Purpose**: Structured return value from agents.

**Contains**:
- `success`: Whether the operation succeeded
- `agent_answer`: Human-readable answer for user
- `sql_query`: The SQL query that was executed
- `query_results`: Raw query results (list of dicts)
- `reasoning`: LLM's reasoning/analysis
- `explanation`: Explanation of what was done
- `schema_info`: Schema information used
- `error`: Error message if failed
- `summary`: Brief summary of what happened

**Used by**: Planner to understand agent results and decide next steps

---

## Summary

The SQL Agent is a sophisticated system that:

1. **Loads configuration** from JSON files with use case-specific context
2. **Discovers database schema** dynamically with intelligent caching
3. **Generates SQL queries** using LLMs with rich context
4. **Executes queries safely** with limits and error handling
5. **Analyzes results** and provides human-readable answers

**Key Design Principles**:
- **Modularity**: Each module has a clear, single responsibility
- **Caching**: Multiple levels of caching for performance
- **Safety**: Query validation, limits, and timeouts
- **Flexibility**: Use case configuration allows multiple domains
- **Error Recovery**: Retry logic with LLM-powered query fixing

**For Beginners**:
- Start with `sql_agent.py` to understand the main workflow
- Then explore `config.py` to see how configuration works
- Look at `database_tools.py` to understand database operations
- Check `signatures.py` to see how LLM prompts are created
- Use `schema_utils.py` for schema data structures

The system is designed to be maintainable, extensible, and safe for production use.

