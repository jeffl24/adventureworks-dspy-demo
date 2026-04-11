# How the Agent Queries the Postgres Database

A complete beginner's guide to understanding how the SQL Agent queries the Postgres database, step by step.

---

## 📚 Overview

When a user asks a question like **"What is the latest pH value for equipment X?"**, the system goes through a multi-stage process:

1. **Configuration Loading** - Set up database connections
2. **Schema Discovery** - Find out what tables and columns exist
3. **Query Generation** - Use AI to create a SQL query
4. **Query Execution** - Run the query against the database
5. **Result Analysis** - Interpret the results and provide an answer

Let's trace through each stage in detail.

---

## 🗂️ Key Files Involved

Here are the main files that work together to query the database:

| File | Location | Purpose |
|------|----------|---------|
| **sql_agent.py** | `api/src/agents/sql_agent/sql_agent.py` | Main orchestrator - coordinates the entire workflow |
| **config.py** | `api/src/agents/sql_agent/config.py` | Loads database connection settings |
| **database_tools.py** | `api/src/agents/sql_agent/database_tools.py` | Handles actual database operations |
| **signatures.py** | `api/src/agents/sql_agent/signatures.py` | Defines AI prompts for query generation |
| **sql-agent-config.json** | `api/sql-agent-config.json` | Configuration file with database settings |
| **environment.py** | `api/src/app_config/environment.py` | Environment variables for connection |

---

## 🔧 Stage 1: Configuration & Connection Setup

### **Step 1.1: Load Environment Variables**

**File:** `api/src/app_config/environment.py:102-110`

```python
SQL_AGENT_CONNECTION_STRING = TIMESCALE_CONNECTION_STRING

# These can override specific components
SQL_AGENT_DB_HOST = os.getenv("SQL_AGENT_DB_HOST")      # e.g., "localhost"
SQL_AGENT_DB_PORT = os.getenv("SQL_AGENT_DB_PORT")      # e.g., "5432"
SQL_AGENT_DB_NAME = os.getenv("SQL_AGENT_DB_NAME")      # e.g., "postgres"
SQL_AGENT_DB_USER = os.getenv("SQL_AGENT_DB_USER")      # e.g., "postgres"
SQL_AGENT_DB_PASSWORD = os.getenv("SQL_AGENT_DB_PASSWORD")
```

**What's happening:**
- The system reads environment variables from your `.env` file
- `SQL_AGENT_CONNECTION_STRING` contains the full database URL
- Individual components can override parts of the connection string

**Example connection string:**
```
postgresql://postgres:password@localhost:5432/postgres
```

### **Step 1.2: Parse Configuration File**

**File:** `api/src/agents/sql_agent/config.py:104-156`

```python
class SQLAgentConfigLoader:
    def load_config(self) -> SQLAgentConfig:
        # 1. Read sql-agent-config.json
        with open("sql-agent-config.json", "r") as f:
            raw_config = json.load(f)

        # 2. Substitute environment variables
        processed_config = self._substitute_env_vars(raw_config)

        # 3. Parse into structured objects
        config = self._parse_config(processed_config)

        return config
```

**What's happening:**
1. Reads `sql-agent-config.json` file
2. Replaces `${VARIABLE_NAME}` with actual environment variable values
3. Creates structured configuration objects

**Example from sql-agent-config.json:**
```json
{
  "useCase": "industrial_sensors",
  "databases": {
    "primary": {
      "name": "Primary Database",
      "type": "postgresql",
      "enabled": true
    }
  },
  "safety": {
    "allowedOperations": ["SELECT"],
    "prohibitedKeywords": ["DROP", "DELETE", "UPDATE"]
  }
}
```

### **Step 1.3: Create Database Connection**

**File:** `api/src/agents/sql_agent/database_tools.py:98-141`

```python
class DatabaseManager:
    def _setup_connections(self):
        primary_db = self.config_loader.get_primary_database()

        # Create PostgreSQL connection URL
        db_url = f"postgresql+asyncpg://{primary_db.user}:{primary_db.password}@{primary_db.host}:{primary_db.port}/{primary_db.database}"

        # Create async database engine
        engine = create_async_engine(
            db_url,
            pool_size=5,           # Maximum 5 connections in pool
            max_overflow=10,       # Allow 10 extra connections
            pool_pre_ping=True,    # Check connections before using
            pool_recycle=3600,     # Recycle connections after 1 hour
        )

        # Create session maker for creating database sessions
        session_maker = sessionmaker(
            engine,
            class_=AsyncSession,
            expire_on_commit=False
        )

        self.engines[primary_db.name] = engine
        self.session_makers[primary_db.name] = session_maker
```

**What's happening:**
1. Builds the full database URL from config
2. Creates an **async engine** using SQLAlchemy with `asyncpg` driver
3. Sets up a **connection pool** (reuses connections instead of creating new ones)
4. Creates a **session maker** (factory for creating database sessions)

**Real-world analogy:**
- **Engine** = The factory that manages connections to the database
- **Connection Pool** = A pool of pre-made connections ready to use (like a taxi stand)
- **Session Maker** = A blueprint for creating database sessions
- **Session** = An actual conversation with the database (created when needed)

---

## 🔍 Stage 2: Schema Discovery (What Tables Exist?)

When the SQL Agent starts, it needs to know what tables and columns are available in the database.

### **Step 2.1: Check Cache First**

**File:** `api/src/agents/sql_agent/database_tools.py:177-208`

```python
async def get_database_schema(self) -> str:
    # Get database configuration for cache key
    db_config = self.config_loader.get_primary_database()
    cache_key = _get_cache_key(db_config)  # MD5 hash of connection details

    # Check if schema is already cached
    if cache_key in _schema_cache:
        cached_data, timestamp = _schema_cache[cache_key]

        # Check if cache is still valid (not expired)
        if _is_cache_valid(timestamp, cache_ttl=3600):  # 1 hour TTL
            logger.info("Using cached schema data")
            return json.dumps(cached_data, indent=2)
```

**What's happening:**
- Before querying the database, check if we already discovered the schema recently
- Cache is stored in memory with a 1-hour expiration time
- Cache key is based on database connection details (host, port, database name)

**Why caching?**
Schema discovery is expensive (multiple queries). Caching speeds up subsequent requests.

### **Step 2.2: Discover Tables, Columns, and Relationships**

**File:** `api/src/agents/sql_agent/database_tools.py:216-341`

```python
# Query 1: Get all tables
tables_query = """
SELECT table_name, table_type
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_name LIKE 'tags%'     -- Include patterns
  AND table_name NOT LIKE 'django_%'  -- Exclude patterns
ORDER BY table_name;
"""

# Query 2: Get all columns for those tables
columns_query = """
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
WHERE table_schema = 'public'
  AND table_name LIKE 'tags%'
ORDER BY table_name, ordinal_position;
"""

# Query 3: Get foreign key relationships
fk_query = """
SELECT
    tc.table_name,
    kcu.column_name,
    ccu.table_name AS foreign_table_name,
    ccu.column_name AS foreign_column_name
FROM information_schema.table_constraints AS tc
JOIN information_schema.key_column_usage AS kcu
    ON tc.constraint_name = kcu.constraint_name
JOIN information_schema.constraint_column_usage AS ccu
    ON ccu.constraint_name = tc.constraint_name
WHERE tc.constraint_type = 'FOREIGN KEY'
    AND tc.table_schema = 'public';
"""

# Execute all queries
async with session_maker() as session:
    tables_result = await session.execute(text(tables_query))
    tables = [{"name": row[0], "type": row[1]} for row in tables_result.fetchall()]

    columns_result = await session.execute(text(columns_query))
    columns_data = columns_result.fetchall()

    fk_result = await session.execute(text(fk_query))
    foreign_keys = [...]
```

**What's happening:**
1. **Query 1**: Gets all table names from `information_schema.tables`
   - Filters by include patterns (e.g., `tags*`)
   - Excludes system tables (e.g., `django_*`, `auth_*`, `plants_*`)

2. **Query 2**: Gets all column details from `information_schema.columns`
   - Column name, data type, nullable, default value, etc.

3. **Query 3**: Gets foreign key relationships
   - Which columns reference other tables

**Result Structure:**
```json
{
  "success": true,
  "table_count": 15,
  "tables": {
    "tags": {
      "type": "BASE TABLE",
      "columns": [
        {
          "name": "id",
          "data_type": "integer",
          "is_nullable": "NO",
          "position": 1
        },
        {
          "name": "name",
          "data_type": "character varying",
          "is_nullable": "YES",
          "max_length": 255,
          "position": 2
        }
      ],
      "foreign_keys": []
    },
    "tags_telemetry_floats": {
      "type": "BASE TABLE",
      "columns": [...],
      "foreign_keys": [
        {
          "column": "tag_id",
          "references_table": "tags",
          "references_column": "id"
        }
      ]
    }
  }
}
```

### **Step 2.3: Cache the Results**

**File:** `api/src/agents/sql_agent/database_tools.py:330-339`

```python
# Cache the successful result
if cache_enabled:
    _schema_cache[cache_key] = (schema_data, time.time())
    logger.info(f"Cached schema discovery results (TTL: 3600s)")
```

**What's happening:**
- Store the schema data in memory cache
- Include timestamp for expiration checking
- Next request within 1 hour will use cached data

---

## 🤖 Stage 3: Query Generation (AI Creates SQL)

Now that we know what tables exist, we need to generate a SQL query to answer the user's question.

### **Step 3.1: Initialize AI Components**

**File:** `api/src/agents/sql_agent/sql_agent.py:58-87`

```python
class SQLAgent:
    def __init__(self):
        # Load configuration
        self.config_loader = get_sql_agent_config(
            connection_string=SQL_AGENT_CONNECTION_STRING
        )
        self.use_case = self.config_loader.get_current_use_case()

        # Initialize database tools
        self.db_manager = DatabaseManager(self.config_loader)
        self.sql_tools = SQLTools(self.db_manager, self.config_loader)

        # Initialize AI language model
        self._lm = dspy.LM(
            model=SQL_AGENT_LLM_MODEL_ID,  # e.g., "claude-3-5-sonnet-20241022"
            max_tokens=AGENT_MAX_TOKEN_COUNT,
            temperature=AGENT_MODEL_TEMPERATURE,
            cache=ENABLE_DSPY_CACHE,
        )

        # Get AI signatures for the use case
        query_sig, analysis_sig, schema_sig = get_signatures_for_use_case(self.use_case)

        # Initialize workflow stages
        self.query_generator = dspy.ChainOfThought(query_sig)
        self.result_analyzer = dspy.ChainOfThought(analysis_sig)
```

**What's happening:**
1. Load configuration for database and use case
2. Set up database manager and tools
3. Initialize AI language model (Claude)
4. Create AI "signatures" (prompts) specific to the use case
5. Create query generator and result analyzer

### **Step 3.2: Build AI Prompt (Signature)**

**File:** `api/src/agents/sql_agent/signatures.py:14-80`

```python
def create_sql_query_signature(use_case: UseCaseConfig):
    docstring = f"""Generate SQL queries to answer user questions about {use_case.description}.

    Your job is to answer users' questions by generating SQL queries.

    Instructions:
    1. Only generate SELECT queries (read-only)
    2. CRITICAL: You MUST ONLY use tables from schema_info.tables
    3. NEVER invent table names
    4. Use exact column names from schema_info
    5. Break complex questions into simpler queries
    6. Limit results appropriately

    SYSTEM PURPOSE: {use_case.system_purpose}

    PRIMARY DATA SOURCES:
    - {use_case.primary_data_sources}

    SCHEMA CONTEXT: {use_case.schema_context}

    QUERY EXAMPLES:
    - What is the latest pH value for equipment X?
    - Show me temperature readings for the last 24 hours
    """

    class SQLQuerySignature(dspy.Signature):
        __doc__ = docstring

        current_date: str = dspy.InputField(desc="Today's date and time")
        question: str = dspy.InputField(desc="The user's question")
        retrieved_facts: str = dspy.InputField(desc="Relevant facts")
        schema_info: DatabaseSchemaInfo = dspy.InputField(desc="Database schema")

        reasoning: str = dspy.OutputField(desc="Step-by-step reasoning")
        sql_query: str = dspy.OutputField(desc="The SQL query to execute")
        explanation: str = dspy.OutputField(desc="Explanation of the query")

    return SQLQuerySignature
```

**What's happening:**
- Creates a detailed prompt for the AI
- Includes use case description, examples, and constraints
- Defines inputs (question, schema) and outputs (query, reasoning, explanation)

### **Step 3.3: Call AI to Generate Query**

**File:** `api/src/agents/sql_agent/sql_agent.py:112-134`

```python
# Call AI to generate SQL query
with dspy.context(lm=self.lm, track_usage=True):
    query_result = await self.query_generator.acall(
        current_date=get_agent_datetime(),  # "2024-11-18 15:30:00 UTC"
        question=context.current_question,   # "What is the latest pH value?"
        retrieved_facts=getattr(context, "retrieved_facts", ""),
        schema_info=schema_info,             # Full database schema
    )

original_query = query_result.sql_query.strip()
generation_reasoning = query_result.reasoning
generation_explanation = query_result.explanation
```

**What's happening:**
1. Calls the AI language model (Claude) with:
   - Current date/time
   - User's question
   - Any relevant facts
   - Full database schema

2. AI responds with:
   - **sql_query**: The actual SQL to execute
   - **reasoning**: Step-by-step thought process
   - **explanation**: Human-readable description

**Example AI Response:**

**User Question:** "What is the latest pH value for pump 001?"

**AI Reasoning:**
```
1. Need to find tags related to pH for equipment 'pump 001'
2. Search tags table for name containing 'pH' and equipment key 'PUMP-001'
3. Check data_type to determine correct telemetry table
4. Join tags to appropriate telemetry table
5. Order by timestamp DESC and limit 1 to get latest value
```

**Generated SQL:**
```sql
SELECT
    t.name AS tag_name,
    t.units,
    ttf.value,
    ttf.timestamp
FROM tags t
JOIN tags_equipmentinstance ei ON t.container_id = ei.id
JOIN tags_telemetry_floats ttf ON t.id = ttf.tag_id
WHERE t.name ILIKE '%pH%'
  AND ei.key = 'PUMP-001'
  AND t.deleted_at IS NULL
  AND t.data_type = 'float'
ORDER BY ttf.timestamp DESC
LIMIT 1;
```

**Explanation:**
```
This query finds the latest pH sensor reading for equipment 'PUMP-001'
by joining the tags table with the equipment instance table and the
float telemetry table, then sorting by timestamp to get the most recent value.
```

---

## ⚙️ Stage 4: Query Execution

Now we have a SQL query. Time to run it against the database!

### **Step 4.1: Validate and Apply Limits**

**File:** `api/src/agents/sql_agent/database_tools.py:506-536`

```python
def _apply_query_limits(self, query: str) -> str:
    """Apply query limits if necessary."""
    default_limit = self.query_limits["defaultLimit"]  # 100
    max_limit = self.query_limits["maxLimit"]          # 1000

    # If query already has LIMIT, validate it
    if "limit" in query.lower():
        # Extract limit value
        current_limit = int(limit_part)

        # If exceeds max, replace with max
        if current_limit > max_limit:
            return query[:limit_index] + f"LIMIT {max_limit}"
    else:
        # Add default limit if required
        if self.safety_config.get("requireLimitClause", False):
            query += f" LIMIT {default_limit}"

    return query
```

**What's happening:**
- Checks if query has a LIMIT clause
- If limit exceeds max (1000), caps it
- If no limit and required, adds default limit (100)

**Safety Features:**
- Prevents queries that return millions of rows
- Protects database from expensive operations

### **Step 4.2: Execute Query with Timeout**

**File:** `api/src/agents/sql_agent/database_tools.py:422-481`

```python
async def execute_sql_query(self, query: str) -> str:
    """Execute a read-only SQL query and return results."""
    try:
        session_maker = self.db_manager.get_primary_session_maker()

        # Apply query limits
        modified_query = self._apply_query_limits(query)

        async with session_maker() as session:
            # Set query timeout (30 seconds)
            timeout = self.safety_config.get("maxExecutionTime", 30)

            # Execute query with timeout
            result = await asyncio.wait_for(
                session.execute(text(modified_query)),
                timeout=timeout
            )

            # Fetch all rows
            rows = result.fetchall()
            columns = list(result.keys())  # Column names

            # Convert results to list of dictionaries
            results = []
            for row in rows:
                row_dict = dict(zip(columns, row))

                # Convert non-serializable types to strings
                for key, value in row_dict.items():
                    if value is not None and not isinstance(value, (str, int, float, bool)):
                        row_dict[key] = str(value)

                results.append(row_dict)

            return json.dumps({
                "success": True,
                "results": results,
                "row_count": len(results),
                "columns": columns,
                "query": modified_query,
            }, indent=2)

    except asyncio.TimeoutError:
        return json.dumps({"error": "Query execution timeout", "query": query})
    except Exception as e:
        return json.dumps({"error": str(e), "query": query})
```

**What's happening:**

1. **Get Session**: Create a database session from session maker
2. **Apply Limits**: Modify query to add/enforce limits
3. **Set Timeout**: Maximum 30 seconds for execution
4. **Execute Query**: Run SQL against database using `asyncio.wait_for`
5. **Fetch Results**: Get all rows and column names
6. **Convert to JSON**: Transform rows into list of dictionaries
7. **Handle Types**: Convert dates, decimals, etc. to strings for JSON
8. **Return**: JSON string with results or error

**Example Result:**
```json
{
  "success": true,
  "row_count": 1,
  "columns": ["tag_name", "units", "value", "timestamp"],
  "results": [
    {
      "tag_name": "pH Sensor",
      "units": "pH",
      "value": 7.2,
      "timestamp": "2024-11-18 15:30:00+00:00"
    }
  ],
  "query": "SELECT t.name AS tag_name, t.units, ttf.value..."
}
```

### **Step 4.3: Retry Logic (if query fails)**

**File:** `api/src/agents/sql_agent/sql_agent.py:138-227`

```python
max_attempts = 1  # Can be increased for production

for attempt in range(1, max_attempts + 1):
    try:
        execution_result = await self.sql_tools.execute_sql_query(current_query)
        execution_data = json.loads(execution_result)

        # Success case
        if execution_data and execution_data.get("success"):
            break

        # Error case - try to fix the query
        error_details = execution_data.get("error", "Unknown error")

        # If final attempt, don't try to fix
        if attempt == max_attempts:
            break

        # Use AI to fix the query
        with dspy.context(lm=self.lm):
            fix_result = await self.query_fixer.acall(
                current_date=get_agent_datetime(),
                original_question=context.current_question,
                failed_query=current_query,
                error_details=error_details,
                schema_info=schema_info,
            )

        # Use corrected query for next attempt
        current_query = fix_result.corrected_query.strip()

    except Exception as e:
        logger.error(f"Attempt {attempt} failed: {e}")
        if attempt == max_attempts:
            break
```

**What's happening:**
1. Try to execute query
2. If it fails, use AI to analyze error and fix query
3. Retry with corrected query
4. Repeat up to max_attempts times

**Example Fix:**

**Original Query (failed):**
```sql
SELECT * FROM sensor_readings WHERE id = 1;
```

**Error:**
```
ERROR: relation "sensor_readings" does not exist
```

**AI Fix Analysis:**
```
The table name "sensor_readings" does not exist.
Based on schema_info, the correct table is "tags_telemetry_floats".
```

**Corrected Query:**
```sql
SELECT * FROM tags_telemetry_floats WHERE tag_id = 1 LIMIT 100;
```

---

## 📊 Stage 5: Result Analysis

Finally, we have query results. Now we need to analyze them and provide a human-readable answer.

### **Step 5.1: Prepare Results for AI**

**File:** `api/src/agents/sql_agent/sql_agent.py:247-268`

```python
query_results = execution_data.get("results", [])
row_count = execution_data.get("row_count", 0)

if row_count == 0:
    return AgentPrediction(
        success=True,
        agent_answer="No data found matching your query.",
        summary="Query executed successfully but returned no results",
    )

# Format results for analysis
results_json = json.dumps(query_results, indent=2)
use_case_context = self.use_case.result_analysis_context
```

**What's happening:**
- Extract results from execution data
- Check if any rows were returned
- Convert results to formatted JSON string
- Get use case context for analysis

### **Step 5.2: AI Analyzes Results**

**File:** `api/src/agents/sql_agent/sql_agent.py:270-290`

```python
with dspy.context(lm=self.lm, track_usage=True):
    analysis_result = await self.result_analyzer.acall(
        original_question=context.current_question,
        sql_query=current_query,
        query_results=results_json,
        use_case_context=use_case_context,
    )

analyzed_answer = analysis_result.answer
analysis = analysis_result.analysis
```

**What's happening:**
1. Call AI with:
   - Original user question
   - SQL query that was executed
   - Query results (as JSON)
   - Use case context (how to interpret results)

2. AI provides:
   - **answer**: Human-readable answer to user's question
   - **analysis**: Detailed analysis of the data

**Example AI Analysis:**

**Input:**
- Question: "What is the latest pH value for pump 001?"
- Results: `[{"tag_name": "pH Sensor", "units": "pH", "value": 7.2, "timestamp": "2024-11-18 15:30:00+00:00"}]`

**AI Output:**

**Analysis:**
```
The query returned 1 sensor reading for the pH sensor associated with
PUMP-001. The value is 7.2 pH measured at 2024-11-18 15:30:00 UTC.
This is a recent reading within the typical neutral pH range (7.0-7.5).
```

**Answer:**
```
The latest pH value for PUMP-001 is 7.2 pH, measured at 3:30 PM UTC today.
This indicates the equipment is operating within normal pH levels.
```

### **Step 5.3: Return Final Result**

**File:** `api/src/agents/sql_agent/sql_agent.py:292-310`

```python
return AgentPrediction(
    success=True,
    agent_answer=analyzed_answer,
    summary=f"Successfully executed SQL query and analyzed {row_count} rows",
    sql_query=current_query,
    sql_results=query_results,
    row_count=row_count,
    analysis=analysis,
    reasoning=generation_reasoning,
    explanation=generation_explanation,
)
```

**What's happening:**
- Creates an `AgentPrediction` object with all information
- Includes the answer, query, results, and analysis
- This gets returned to the planner
- Planner sends the answer back to the user

---

## 🔄 Complete Flow Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                    USER ASKS QUESTION                        │
│           "What is the latest pH for pump 001?"              │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  STAGE 1: CONFIGURATION & CONNECTION SETUP                   │
│  ─────────────────────────────────────────                   │
│  1. Load environment variables (.env file)                   │
│  2. Parse sql-agent-config.json                              │
│  3. Create database connection pool                          │
│                                                               │
│  Files: environment.py, config.py, database_tools.py         │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  STAGE 2: SCHEMA DISCOVERY                                   │
│  ─────────────────────────────                               │
│  1. Check cache (1 hour TTL)                                 │
│  2. If not cached:                                           │
│     a. Query information_schema.tables                       │
│     b. Query information_schema.columns                      │
│     c. Query foreign key relationships                       │
│  3. Cache results for future use                             │
│                                                               │
│  Result: JSON with tables, columns, data types               │
│  Files: database_tools.py                                    │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  STAGE 3: QUERY GENERATION                                   │
│  ─────────────────────────────                               │
│  1. Build AI prompt with:                                    │
│     - User question                                          │
│     - Database schema                                        │
│     - Use case context                                       │
│     - Examples                                               │
│  2. Call AI (Claude) to generate SQL                         │
│  3. AI returns:                                              │
│     - SQL query                                              │
│     - Reasoning                                              │
│     - Explanation                                            │
│                                                               │
│  Files: signatures.py, sql_agent.py                          │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  STAGE 4: QUERY EXECUTION                                    │
│  ─────────────────────────────                               │
│  1. Validate query safety                                    │
│  2. Apply limits (max 1000 rows)                             │
│  3. Execute query with 30s timeout                           │
│  4. If error:                                                │
│     a. Use AI to analyze error                               │
│     b. Generate corrected query                              │
│     c. Retry execution                                       │
│  5. Return results as JSON                                   │
│                                                               │
│  Files: database_tools.py, sql_agent.py                      │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
┌─────────────────────────────────────────────────────────────┐
│  STAGE 5: RESULT ANALYSIS                                    │
│  ─────────────────────────────                               │
│  1. Check if results are empty                               │
│  2. If has results:                                          │
│     a. Format results as JSON                                │
│     b. Call AI to analyze results                            │
│     c. AI provides human-readable answer                     │
│  3. Return AgentPrediction with:                             │
│     - Answer (for user)                                      │
│     - Query (for transparency)                               │
│     - Results (raw data)                                     │
│     - Analysis (insights)                                    │
│                                                               │
│  Files: sql_agent.py, signatures.py                          │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ↓
┌─────────────────────────────────────────────────────────────┐
│                    USER RECEIVES ANSWER                       │
│  "The latest pH for PUMP-001 is 7.2 pH, measured at          │
│   3:30 PM UTC today. This indicates normal pH levels."       │
└─────────────────────────────────────────────────────────────┘
```

---

## 🔑 Key Technologies Used

### **1. SQLAlchemy (Database ORM)**

```python
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text
```

**What it does:**
- Provides a Pythonic way to interact with databases
- Handles connection pooling automatically
- Supports async operations for better performance

### **2. asyncpg (PostgreSQL Driver)**

```python
db_url = "postgresql+asyncpg://user:pass@host:port/database"
```

**What it does:**
- Fast PostgreSQL driver for Python
- Supports async/await syntax
- Better performance than psycopg2

### **3. DSPy (LLM Framework)**

```python
import dspy

lm = dspy.LM(model="claude-3-5-sonnet-20241022")
query_generator = dspy.ChainOfThought(SQLQuerySignature)
result = await query_generator.acall(question="...")
```

**What it does:**
- Framework for building LLM-powered applications
- Provides structured prompting (Signatures)
- Handles model calls and responses

### **4. Async/Await Pattern**

```python
async def execute_query(self, query: str):
    async with session_maker() as session:
        result = await session.execute(text(query))
        return result.fetchall()
```

**What it does:**
- Allows multiple operations to run concurrently
- Database operations don't block other requests
- Better performance under load

---

## 🛡️ Safety & Security Features

### **1. Read-Only Queries**
- Only `SELECT` statements allowed
- `DROP`, `DELETE`, `UPDATE`, `INSERT` are blocked

### **2. Query Limits**
- Default limit: 100 rows
- Maximum limit: 1000 rows
- Prevents overwhelming queries

### **3. Query Timeout**
- Maximum 30 seconds execution time
- Prevents long-running queries from blocking

### **4. Connection Pooling**
- Reuses database connections
- Limits max connections (5 + 10 overflow)
- Prevents connection exhaustion

### **5. Schema Caching**
- Caches schema for 1 hour
- Reduces database load
- Faster response times

### **6. Table Filtering**
- Only exposes relevant tables
- Hides system tables (`django_*`, `auth_*`)
- Reduces AI confusion

---

## 📝 Summary

**The complete flow in simple terms:**

1. **Setup**: Load config, create database connection pool
2. **Discovery**: Find out what tables and columns exist (cached for 1 hour)
3. **Generation**: Use AI to create a SQL query based on user question
4. **Execution**: Run the query against Postgres (with safety checks)
5. **Analysis**: Use AI to interpret results and provide human answer

**Key Files:**
- `sql_agent.py` - Main orchestrator
- `config.py` - Configuration management
- `database_tools.py` - Database operations
- `signatures.py` - AI prompts
- `sql-agent-config.json` - Settings

**Technologies:**
- SQLAlchemy + asyncpg for database access
- DSPy for AI integration
- Claude for query generation and analysis
- Async/await for performance

This system combines traditional database querying with AI to make querying databases as easy as asking questions in plain English!
