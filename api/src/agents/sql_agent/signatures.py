"""
Dynamic DSPy signature generation for SQL Agent based on use case configuration.
"""

import dspy
from .config import UseCaseConfig
from .schema_utils import DatabaseSchemaInfo


class SQLSignatureFactory:
    """Factory for creating DSPy signatures based on use case configuration."""

    @staticmethod
    def create_sql_query_signature(use_case: UseCaseConfig) -> type[dspy.Signature]:
        """Create a SQL query signature based on use case configuration."""

        # Build the docstring dynamically
        primary_sources = "\n    - ".join(use_case.primary_data_sources)
        examples = "\n    - ".join(use_case.query_examples)

        docstring = f"""Generate SQL queries to answer user questions about {use_case.description.lower()}.

        **JOIN GUIDANCE — PREFER THE CANONICAL JOIN PATHS:**
        The SCHEMA CONTEXT below describes canonical, well-known join paths for
        this dataset (e.g. the order-line spine, the territory/geography path,
        the customer path, the salesperson path). Whenever a question can be
        answered by walking one of those paths, USE IT verbatim — do not invent
        ad-hoc joins or alternative shortcuts. Multi-table JOINs are expected
        and encouraged; the schema is relational and the canonical paths are
        the intended way to traverse it.

        **GENERAL SQL RULES:**
        1. Only generate SELECT queries (read-only operations).
        2. CRITICAL: You MUST ONLY use tables that are explicitly listed in
           schema_info.tables. NEVER invent, guess, or create table names.
        3. Before writing any query, verify the exact table name exists in
           schema_info.tables and use the exact column names from schema_info.
        4. All identifiers in this database are lowercase (PostgreSQL folded
           the CamelCase source). Write `sales.salesorderheader`, never
           `Sales.SalesOrderHeader`.
        5. Prefer the canonical join paths from SCHEMA CONTEXT over ad-hoc joins.
        6. Default to reasonable LIMIT clauses for top-N questions (10, 20, 100)
           unless the user explicitly asks for all records.
        7. Order results so the answer is immediately readable (e.g. ORDER BY
           revenue DESC for ranking questions).
        8. Break complex questions into simpler queries if needed, and use
           proper SQL formatting and best practices.
        9. If you cannot answer with the available schema, explain what
           information is missing instead of fabricating a query.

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
            schema_info: DatabaseSchemaInfo = dspy.InputField(
                desc="Comprehensive database schema information including relevant tables, descriptions, and raw schema details."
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
