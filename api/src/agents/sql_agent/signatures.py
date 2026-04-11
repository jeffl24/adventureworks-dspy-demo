"""
Dynamic DSPy signature generation for SQL Agent based on use case configuration.
"""

import dspy
from .config import UseCaseConfig
from .schema_utils import DatabaseSchemaInfo


class TagIdentificationSignature(dspy.Signature):
    """Identify sensor/tag references in user questions that need to be looked up.

    This signature is used in the first step of a two-step workflow to enforce
    tag lookup before SQL query generation. By identifying tags upfront, we ensure
    the tag lookup tools are ALWAYS used before generating queries.

    Extract any sensor names, tag paths, or tag IDs mentioned in the question.
    Common patterns:
    - Human-readable names: "Feed water pH", "Backwash flow", "Temperature sensor 1"
    - Tag paths: "MCP_PLC/AI/RAW_PH", "MCP_PLC/GENERAL/TOTAL_RAW_FLOW"
    - Tag IDs: numeric IDs like 72, 89, etc.

    If the question asks about sensors generically (e.g., "all temperature sensors",
    "sensors in plant A"), indicate that in needs_schema_query field.
    """

    question: str = dspy.InputField(desc="The user's question about sensor data")

    identified_tag_names: str = dspy.OutputField(
        desc="Comma-separated list of human-readable sensor names found in the question (e.g., 'Feed water pH, Backwash flow'). Empty if none found."
    )
    identified_tag_paths: str = dspy.OutputField(
        desc="Comma-separated list of tag paths found in the question (e.g., 'MCP_PLC/AI/RAW_PH'). Empty if none found."
    )
    identified_tag_ids: str = dspy.OutputField(
        desc="Comma-separated list of numeric tag IDs found in the question (e.g., '72, 89'). Empty if none found."
    )
    needs_schema_query: bool = dspy.OutputField(
        desc="True if the question requires querying the tags table to find tags (e.g., 'all temperature sensors', 'sensors in plant A'), False if specific tags are mentioned"
    )
    reasoning: str = dspy.OutputField(
        desc="Explanation of what tags were identified and why"
    )


class SQLSignatureFactory:
    """Factory for creating DSPy signatures based on use case configuration."""

    @staticmethod
    def create_sql_query_signature(use_case: UseCaseConfig) -> type[dspy.Signature]:
        """Create a SQL query signature based on use case configuration."""

        # Build the docstring dynamically
        primary_sources = "\n    - ".join(use_case.primary_data_sources)
        examples = "\n    - ".join(use_case.query_examples)

        docstring = f"""Generate SQL queries to answer user questions about {use_case.description.lower()}.

        🔴 CRITICAL: TAG METADATA HAS BEEN PRE-FETCHED FOR YOU 🔴

        **MANDATORY WORKFLOW - TAG METADATA IS PROVIDED:**

        Tag information has already been looked up and provided in the tag_metadata field.
        Each tag entry contains:
        - tag_id: The ID to use in WHERE clauses (e.g., 72)
        - data_type: The data type (e.g., 'float', 'double', 'int')
        - telemetry_table_mapping: The EXACT table name to query (e.g., 'tags_telemetry_floats')
        - name, units, description: Metadata for displaying results to the user

        **SQL GENERATION RULES (NO JOINs ALLOWED):**
        - Use ONLY the telemetry table specified in telemetry_table_mapping
        - Use tag_id from the provided metadata in WHERE clause
        - 🚫 ABSOLUTELY FORBIDDEN: DO NOT JOIN tags table with tags_telemetry_* tables
        - 🚫 VIOLATION: Queries like "FROM tags JOIN tags_telemetry_floats ON..." are PROHIBITED
        - ✅ REQUIRED: "FROM tags_telemetry_floats WHERE tag_id = {{id from tag_metadata}}"
        - ✅ REQUIRED: If multiple tags, query each telemetry table separately or use UNION

        **WHY NO JOINs:**
        - Performance: Telemetry tables contain millions of rows; JOINs are extremely slow
        - Architecture: Data is intentionally partitioned by type for optimization
        - Metadata: All tag metadata is already provided in tag_metadata field

        **GENERAL SQL RULES:**
        1. Only generate SELECT queries (read-only operations)
        2. CRITICAL: You MUST ONLY use tables that are explicitly listed in schema_info.tables
        3. NEVER invent, guess, or create table names that are not in schema_info.tables
        4. Before writing any query, verify the exact table name exists in schema_info.tables
        5. Use the exact column names from schema_info - do not invent column names
        6. Break complex questions into simpler queries if needed
        7. Limit results appropriately to avoid overwhelming responses
        8. Use proper SQL formatting and best practices
        9. If you cannot answer with the available schema, explain what information is missing

        SYSTEM PURPOSE: {use_case.system_purpose}

        PRIMARY DATA SOURCES:
        - {primary_sources}
        → {use_case.data_source_description}

        SCHEMA CONTEXT: {use_case.schema_context}
"""

        # Add domain knowledge to the docstring if it exists
        if use_case.domain_knowledge:
            # The domain knowledge is pre-formatted by the config loader
            docstring += f"\n        {use_case.domain_knowledge}\n"

        docstring += f"""
        QUERY EXAMPLES:
        - {examples}

        Always add LIMIT clauses to prevent excessive results unless the user specifically asks for all records.
        """

        # Create the signature class dynamically
        class SQLQuerySignature(dspy.Signature):
            __doc__ = docstring

            current_date: str = dspy.InputField(desc="Today's date and time")
            question: str = dspy.InputField(desc="The user's question about the data")
            retrieved_facts: str = dspy.InputField(
                desc="Any relevant facts from the fact system"
            )
            tag_metadata: str = dspy.InputField(
                desc="Pre-fetched tag metadata from tag lookup tools. JSON string containing list of tag information with tag_id, data_type, telemetry_table_mapping, name, units, and description for each identified tag. Use this metadata to construct queries WITHOUT joining to the tags table."
            )
            schema_info: DatabaseSchemaInfo = dspy.InputField(
                desc="Comprehensive database schema information including relevant tables, descriptions, and raw schema details. Note: The tags table is intentionally excluded - use tag_metadata instead."
            )

            reasoning: str = dspy.OutputField(
                desc="Step-by-step reasoning for the SQL query approach"
            )
            sql_query: str = dspy.OutputField(
                desc="The SQL query to execute (read queries only). This should be raw text, without markdown fences or other formatting."
            )
            explanation: str = dspy.OutputField(
                desc="Human-readable explanation of what the query does"
            )

        return SQLQuerySignature

    @staticmethod
    def create_sql_result_analysis_signature(
        use_case: UseCaseConfig,
    ) -> type[dspy.Signature]:
        """Create a SQL result analysis signature based on use case configuration."""

        docstring = f"""Analyze SQL query results and provide a human-readable answer to the user's question.

        Focus on {use_case.result_analysis_context} when interpreting the results.
        Provide clear, actionable insights based on the {use_case.description.lower()}.
        """

        # Add domain knowledge to the docstring if it exists
        if use_case.domain_knowledge:
            # The domain knowledge is pre-formatted by the config loader
            docstring += f"\n        {use_case.domain_knowledge}\n"

        class DynamicSQLResultAnalysisSignature(dspy.Signature):
            __doc__ = docstring

            original_question: str = dspy.InputField(
                desc="The user's original question"
            )
            sql_query: str = dspy.InputField(desc="The SQL query that was executed")
            query_results: str = dspy.InputField(desc="The results from the SQL query")
            use_case_context: str = dspy.InputField(
                desc="Context about the current use case"
            )

            analysis: str = dspy.OutputField(
                desc=f"Analysis of the results focusing on {use_case.result_analysis_context}"
            )
            answer: str = dspy.OutputField(
                desc="Clear, concise answer to the user's question based on the data"
            )

        return DynamicSQLResultAnalysisSignature

    @staticmethod
    def create_schema_analysis_signature(
        use_case: UseCaseConfig,
    ) -> type[dspy.Signature]:
        """Create a schema analysis signature for understanding database structure."""

        docstring = f"""Analyze database schema information to understand the available data structure.

        Schema context: {use_case.schema_context}
        """

        class DynamicSchemaAnalysisSignature(dspy.Signature):
            __doc__ = docstring

            raw_schema: str = dspy.InputField(desc="Raw database schema information")
            question_context: str = dspy.InputField(
                desc="Context about what the user is asking"
            )

            relevant_tables: str = dspy.OutputField(
                desc="Detailed descriptions of tables that are relevant to the user's question. Include table names and what data they contain. Format as clear descriptions that explain why each table is relevant."
            )
            schema_summary: str = dspy.OutputField(
                desc="Summary of the database structure and capabilities"
            )
            recommendations: str = dspy.OutputField(
                desc="Recommendations for querying this data effectively"
            )

        return DynamicSchemaAnalysisSignature


def get_signatures_for_use_case(use_case: UseCaseConfig) -> tuple:
    """Get all required signatures for a specific use case."""
    factory = SQLSignatureFactory()

    query_signature = factory.create_sql_query_signature(use_case)
    analysis_signature = factory.create_sql_result_analysis_signature(use_case)
    schema_signature = factory.create_schema_analysis_signature(use_case)

    return query_signature, analysis_signature, schema_signature
