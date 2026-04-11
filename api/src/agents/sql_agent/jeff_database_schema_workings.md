# How Database Schema Understanding Works
The codebase uses a multi-layer approach combining dynamic schema discovery, static configuration, and AI-powered analysis. Here's the complete flow:
# 📁 Key Files Involved
sql-agent-config.json - Static schema context & metadata
database_tools.py:177-345 - Dynamic schema discovery from database
schema_utils.py - Schema extraction utilities & caching
sql_agent.py:307-395 - Schema analysis & question-specific filtering
signatures.py - DSPy signatures that inject schema context into LLM prompts
config.py:175-227 - Config parsing & use case loading
# 🔄 Schema Understanding Flow
```
┌─────────────────────────────────────────────────────────────┐
│ 1. STATIC CONFIGURATION (sql-agent-config.json)            │
├─────────────────────────────────────────────────────────────┤
│ • schemaContext: Human-readable schema documentation        │
│ • dataSourceDescription: How data is organized              │
│ • queryExamples: Example queries for this schema            │
│ • tableFiltering: Include/exclude patterns                  │
│ • domainKnowledge: Business rules & context (optional)      │
└────────────────┬────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. DYNAMIC SCHEMA DISCOVERY (database_tools.py)            │
├─────────────────────────────────────────────────────────────┤
│ SQLTools.get_database_schema():                             │
│ • Queries information_schema.tables (with filtering)        │
│ • Queries information_schema.columns (data types, etc)      │
│ • Queries foreign key relationships                         │
│ • Returns: JSON with actual DB structure                    │
│                                                             │
│ Result cached in _schema_cache (TTL: 1 hour by default)    │
└────────────────┬────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. AI-POWERED SCHEMA ANALYSIS (sql_agent.py)               │
├─────────────────────────────────────────────────────────────┤
│ SQLAgent._handle_schema_discovery():                        │
│ • Gets raw schema from step 2                               │
│ • Uses LLM with SchemaAnalysisSignature to:                 │
│   - Identify relevant_tables for current question           │
│   - Generate schema_summary                                 │
│   - Create recommendations for querying                     │
│ • Filters schema to only relevant tables                    │
│ • Returns: DatabaseSchemaInfo object                        │
└────────────────┬────────────────────────────────────────────┘
                 │
                 ▼
┌─────────────────────────────────────────────────────────────┐
│ 4. SCHEMA INJECTION INTO LLM (signatures.py)               │
├─────────────────────────────────────────────────────────────┤
│ SQLSignatureFactory creates prompts containing:             │
│ • Static context from sql-agent-config.json                 │
│ • Dynamic schema from DatabaseSchemaInfo                    │
│ • Domain knowledge (if configured)                          │
│ • Query examples                                            │
│                                                             │
│ LLM receives full context to generate accurate SQL          │
└─────────────────────────────────────────────────────────────┘
```

# 🔍 Detailed Breakdown
## Step 1: Static Configuration (sql-agent-config.json)
This file provides:
* Line 12: schemaContext - Detailed explanation of how tables relate (e.g., "tags table contains metadata, join by tag_id")
* Line 10: dataSourceDescription - High-level data organization
* Line 13-33: queryExamples - Sample questions the system should handle
* Line 37-59: tableFiltering - Which tables to include/exclude from discovery
* Line 35: resultAnalysisContext - How to interpret query results
## Step 2: Dynamic Discovery (database_tools.py:177-345)
The get_database_schema() method:
```
# Queries PostgreSQL information_schema
tables_query = """
    SELECT table_name, table_type
    FROM information_schema.tables
    WHERE table_schema = 'public' AND {table_filter_clause}
"""

columns_query = """
    SELECT table_name, column_name, data_type, is_nullable, ...
    FROM information_schema.columns
    WHERE table_schema = 'public' AND {table_filter_clause}
"""

fk_query = """
    SELECT tc.table_name, kcu.column_name, ccu.table_name AS foreign_table_name, ...
    FROM information_schema.table_constraints AS tc
    JOIN ...
    WHERE tc.constraint_type = 'FOREIGN KEY'
"""
```

Caching: Results stored in _schema_cache with MD5 key based on connection details (database_tools.py:24-37)

## Step 3: AI Analysis (sql_agent.py:340-395)
```
# LLM analyzes raw schema in context of user's question
schema_analysis = await self.schema_analyzer.acall(
    raw_schema=json.dumps(schema_data["tables"], indent=2),
    question_context=context.current_question,
)

# Output: Only relevant tables for this specific question
relevant_tables = schema_analysis.relevant_tables
recommendations = schema_analysis.recommendations
schema_summary = schema_analysis.schema_summary
```

## Step 4: Schema Context Building (signatures.py:14-80)
The SQLQuerySignature embeds everything into the LLM prompt:

```
docstring = f"""Generate SQL queries to answer user questions about {use_case.description}.
    
    SYSTEM PURPOSE: {use_case.system_purpose}
    
    PRIMARY DATA SOURCES:
    - {use_case.primary_data_sources}
    
    SCHEMA CONTEXT: {use_case.schema_context}  # From config.json
    
    {use_case.domain_knowledge}  # Optional business rules
    
    QUERY EXAMPLES: {use_case.query_examples}
"""
```

Then the filtered schema is passed as a structured input field:

```
schema_info: DatabaseSchemaInfo = dspy.InputField(
    desc="Comprehensive database schema information..."
)
```

## 🎯 Key Design Decisions
1. Two-tier schema: Static documentation (config.json) + dynamic discovery (information_schema)
1. Question-specific filtering: LLM analyzes which tables are relevant to each question
1. Caching: Schema discovery results cached to avoid repeated DB queries
1. Table filtering: includePatterns/excludePatterns reduce noise from irrelevant tables
1. Domain knowledge: Optional business rules/mappings from external JSON files

## 💡 Example: "What is the pH of equipment X?"
1. Config provides context: "tags table has metadata, telemetry tables have readings, join by tag_id"
1. DB discovery finds: tags, tags_telemetry_doubles, tags_telemetry_floats, etc.
1. LLM analysis determines: Only need tags and tags_telemetry_doubles for pH query
1. Query generation: LLM generates SQL joining those tables with proper column names
1. Result analysis: LLM interprets results using resultAnalysisContext from config

## 🔧 Schema Understanding Utilities
* schema_utils.py:57-111: get_schema_from_context_or_cache() - Retrieves cached schema
* schema_utils.py:131-191: generate_table_filter_sql() - Converts glob patterns to SQL LIKE clauses
* sql_agent.py:397-490: _parse_table_information() - Extracts table names from LLM output

This hybrid approach gives you both structure (from config) and flexibility (from dynamic discovery + AI filtering)!
