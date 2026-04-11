import json
import logging
from typing import Optional
import dspy

from src.app_config.environment import (
    ENABLE_DSPY_CACHE,
    SQL_AGENT_LLM_MODEL_ID,
    AGENT_MAX_TOKEN_COUNT,
    AGENT_MODEL_TEMPERATURE,
    SQL_AGENT_CONNECTION_STRING,
    get_agent_datetime,
)
from src.agents.agent_base.agent import DSPyAgentBase, AgentPrediction
from .config import get_sql_agent_config
from .database_tools import DatabaseManager, SQLTools
from .signatures import get_signatures_for_use_case, TagIdentificationSignature
from .schema_utils import DatabaseSchemaInfo, TableInfo

logger = logging.getLogger(__name__)


class SQLQueryFixSignature(dspy.Signature):
    """Analyze failed SQL queries and generate corrections or improvements."""

    current_date: str = dspy.InputField(desc="Today's date and time")
    original_question: str = dspy.InputField(desc="The user's original question")
    failed_query: str = dspy.InputField(desc="The SQL query that failed to execute")
    error_details: str = dspy.InputField(desc="Details about the SQL error")
    schema_info: DatabaseSchemaInfo = dspy.InputField(
        desc="Comprehensive database schema information including relevant tables, descriptions, and raw schema details"
    )

    error_analysis: str = dspy.OutputField(
        desc="Analysis of what went wrong with the SQL query"
    )
    corrected_query: str = dspy.OutputField(
        desc="Corrected SQL query that should execute successfully"
    )
    fix_explanation: str = dspy.OutputField(
        desc="Explanation of what was changed to fix the query"
    )


class SQLAgent(DSPyAgentBase):
    """Unified SQL agent that handles schema discovery, query generation, retry logic, and result analysis.

    This agent follows the same pattern as ElasticsearchAgent but for SQL databases.
    It combines the functionality of the previous SQLSchemaAgent, SQLQueryAgent, and SQLQueryFixAgent
    into a single cohesive workflow that returns analyzed insights to the planner.
    """

    @classmethod
    def get_description(cls) -> str:
        """Get a description of what this agent does"""
        return "Analyzing database schema and executing SQL queries..."

    def __init__(self):
        super().__init__()

        # Initialize SQL agent configuration and tools
        self.config_loader = get_sql_agent_config(
            connection_string=SQL_AGENT_CONNECTION_STRING
        )
        self.use_case = self.config_loader.get_current_use_case()

        # Initialize database manager and tools
        self.db_manager = DatabaseManager(self.config_loader)
        self.sql_tools = SQLTools(self.db_manager, self.config_loader)

        # NOTE: Phase 5 will rewrite this agent for the AdventureWorks
        # schema. The tag-lookup workflow (self.tag_lookup_tools, tag
        # identification/lookup stages in _execute_sql_workflow) is dead
        # code until then — it was tied to the water-treatment telemetry
        # `tags` / `tags_telemetry_*` tables which no longer exist.

        # Initialize DSPy language model
        self._lm = dspy.LM(
            model=SQL_AGENT_LLM_MODEL_ID,
            max_tokens=AGENT_MAX_TOKEN_COUNT,
            temperature=AGENT_MODEL_TEMPERATURE,
            cache=ENABLE_DSPY_CACHE,
            cache_in_memory=ENABLE_DSPY_CACHE,
        )

        # Get signatures for the current use case
        query_sig, analysis_sig, schema_sig = get_signatures_for_use_case(self.use_case)

        # Initialize workflow stages
        self.schema_analyzer = dspy.ChainOfThought(schema_sig)

        # Two-step workflow: FORCED tag identification and lookup before query generation
        # Step 1: Identify tags in the user's question
        self.tag_identifier = dspy.ChainOfThought(TagIdentificationSignature)

        # Step 2: Generate SQL query with pre-fetched tag metadata (NO tools, NO ReAct)
        # This ensures the LLM cannot skip tag lookup - it's already done for them
        self.query_generator = dspy.ChainOfThought(query_sig)

        self.query_fixer = dspy.ChainOfThought(SQLQueryFixSignature)
        self.result_analyzer = dspy.ChainOfThought(analysis_sig)

    @property
    def lm(self):
        """Get the language model for this agent"""
        return self._lm

    async def aforward(self, context) -> AgentPrediction:
        """Execute the SQL workflow: schema discovery → query generation → execution with retry → result analysis"""

        logger.info("Executing unified SQL agent workflow")

        try:
            # Use a single dspy.context() block for ALL LLM operations to ensure
            # unified MLflow tracing (all operations appear under one trace span)
            with dspy.context(lm=self.lm, track_usage=True, callbacks=self.callbacks):
                # Stage 1: Schema Discovery (with caching)
                logger.info("Stage 1: Schema discovery and caching")
                schema_info = await self._handle_schema_discovery(context)

                if not schema_info:
                    return AgentPrediction(
                        success=False,
                        error="Schema discovery failed",
                        agent_answer="Unable to access database schema. Please check database connectivity.",
                        summary="Database schema discovery failed",
                    )

                # Stage 2-4: Tag identification, query generation, execution, and analysis
                return await self._execute_sql_workflow(context, schema_info)

        except Exception as e:
            logger.error(f"Error in unified SQL agent: {e}")
            return AgentPrediction(
                success=False,
                error=str(e),
                agent_answer="I encountered an error while analyzing the database. Please try rephrasing your question.",
                summary=f"SQL agent error: {str(e)}",
            )

    async def _execute_sql_workflow(self, context, schema_info) -> AgentPrediction:
        """Execute the main SQL workflow within a single dspy.context() for unified tracing.

        This method contains all LLM operations and should be called within a dspy.context() block.
        """
        # Stage 2: Forced Two-Step Tag Lookup and Query Generation
        logger.info("Stage 2A: Identifying tags in user question")

        # STEP 1: Identify tags mentioned in the question
        tag_identification = await self.tag_identifier.acall(
            question=context.current_question
        )

        logger.info(f"Tag identification result: {tag_identification.reasoning}")
        logger.info(f"  - Tag names: {tag_identification.identified_tag_names}")
        logger.info(f"  - Tag paths: {tag_identification.identified_tag_paths}")
        logger.info(f"  - Tag IDs: {tag_identification.identified_tag_ids}")
        logger.info(f"  - Needs schema query: {tag_identification.needs_schema_query}")

        # STEP 2: Look up each identified tag using the appropriate tool
        logger.info("Stage 2B: Looking up tag metadata (FORCED)")
        tag_metadata_list = []

        # Look up by human-readable names
        if tag_identification.identified_tag_names.strip():
            tag_names = [name.strip() for name in tag_identification.identified_tag_names.split(',') if name.strip()]
            for tag_name in tag_names:
                logger.info(f"Looking up tag by human name: {tag_name}")
                try:
                    # Use async method directly since we're in an async context
                    metadata_json = await self.tag_lookup_tools.lookup_tag_by_human_name(tag_name)
                    metadata = json.loads(metadata_json)
                    if metadata.get("success"):
                        tag_metadata_list.append(metadata)
                        logger.info(f"  ✓ Found: tag_id={metadata.get('tag_id')}, table={metadata.get('telemetry_table_mapping')}")
                    else:
                        logger.warning(f"  ✗ Not found: {metadata.get('error')}")
                except Exception as e:
                    logger.error(f"Error looking up tag '{tag_name}': {e}")

        # Look up by tag paths
        if tag_identification.identified_tag_paths.strip():
            tag_paths = [path.strip() for path in tag_identification.identified_tag_paths.split(',') if path.strip()]
            for tag_path in tag_paths:
                logger.info(f"Looking up tag by path: {tag_path}")
                try:
                    # Use async method directly since we're in an async context
                    metadata_json = await self.tag_lookup_tools.lookup_tag_by_tag_path(tag_path)
                    metadata = json.loads(metadata_json)
                    if metadata.get("success"):
                        tag_metadata_list.append(metadata)
                        logger.info(f"  ✓ Found: tag_id={metadata.get('tag_id')}, table={metadata.get('telemetry_table_mapping')}")
                    else:
                        logger.warning(f"  ✗ Not found: {metadata.get('error')}")
                except Exception as e:
                    logger.error(f"Error looking up tag path '{tag_path}': {e}")

        # Look up by tag IDs
        if tag_identification.identified_tag_ids.strip():
            tag_ids = [tid.strip() for tid in tag_identification.identified_tag_ids.split(',') if tid.strip()]
            for tag_id_str in tag_ids:
                try:
                    tag_id = int(tag_id_str)
                    logger.info(f"Looking up tag by ID: {tag_id}")
                    # Use async method directly since we're in an async context
                    metadata_json = await self.tag_lookup_tools.lookup_tag_by_id(tag_id)
                    metadata = json.loads(metadata_json)
                    if metadata.get("success"):
                        tag_metadata_list.append(metadata)
                        logger.info(f"  ✓ Found: tag_id={metadata.get('tag_id')}, table={metadata.get('telemetry_table_mapping')}")
                    else:
                        logger.warning(f"  ✗ Not found: {metadata.get('error')}")
                except ValueError:
                    logger.error(f"Invalid tag ID format: {tag_id_str}")
                except Exception as e:
                    logger.error(f"Error looking up tag ID '{tag_id_str}': {e}")

        # Convert tag metadata to JSON string for the query generator
        tag_metadata_json = json.dumps(tag_metadata_list, indent=2)
        logger.info(f"Collected metadata for {len(tag_metadata_list)} tags")

        # STEP 3: Generate SQL query with pre-fetched tag metadata
        logger.info("Stage 2C: Generating SQL query with pre-fetched tag metadata (NO tools, NO JOINs possible)")

        query_result = await self.query_generator.acall(
            current_date=get_agent_datetime(),
            question=context.current_question,
            retrieved_facts=getattr(context, "retrieved_facts", ""),
            tag_metadata=tag_metadata_json,
            schema_info=schema_info,
        )

        # Extract query and reasoning from ChainOfThought result
        original_query = query_result.sql_query.strip() if hasattr(query_result, 'sql_query') else ""
        generation_reasoning = query_result.reasoning if hasattr(query_result, 'reasoning') else ""
        generation_explanation = query_result.explanation if hasattr(query_result, 'explanation') else ""

        # VALIDATION: Check if the query contains forbidden JOINs (safety check)
        if self._contains_forbidden_join(original_query):
            logger.error(f"🚫 VALIDATION FAILED: Query contains forbidden JOIN operation!")
            logger.error(f"Generated query: {original_query}")
            return AgentPrediction(
                success=False,
                error="Query validation failed: JOIN operations between tags and tags_telemetry_* tables are prohibited. The system uses a two-step workflow where tag metadata is pre-fetched.",
                agent_answer="I attempted to generate a query with a JOIN operation between the tags table and telemetry tables, which violates the system's architectural design. The tag metadata has already been provided separately. Please report this as a bug - the forced workflow should prevent this.",
                sql_query=original_query,
                summary="Query validation failed: prohibited JOIN detected",
                reasoning=generation_reasoning,
                explanation=generation_explanation,
            )
        else:
            logger.info("✓ Query validation passed: No forbidden JOINs detected")

        if not original_query:
            return AgentPrediction(
                success=False,
                error="Empty SQL query generated",
                agent_answer="I was unable to generate a SQL query for your question. The question might not be answerable with the available database schema.",
                summary="Failed to generate SQL query",
                reasoning=generation_reasoning,
            )

        logger.info(f"Generated query with reasoning: {generation_reasoning}")

        # Stage 3: Query Execution with Retry Logic
        logger.info("Stage 3: Executing SQL query with retry logic")

        max_attempts = 1  # Single attempt for local development
        current_query = original_query
        execution_data = None
        attempt_details = []

        for attempt in range(1, max_attempts + 1):
            logger.info(f"Query execution attempt {attempt}/{max_attempts}")

            try:
                execution_result = await self.sql_tools.execute_sql_query(
                    current_query
                )
                execution_data = json.loads(execution_result)
            except json.JSONDecodeError as e:
                error_details = f"Failed to parse SQL execution results: {str(e)}"
                attempt_details.append(f"Attempt {attempt} failed: {error_details}")
                logger.error(f"JSON parsing error on attempt {attempt}: {e}")

                if attempt == max_attempts:
                    break
                continue
            except Exception as e:
                error_details = f"SQL execution error: {str(e)}"
                attempt_details.append(f"Attempt {attempt} failed: {error_details}")
                logger.error(f"SQL execution exception on attempt {attempt}: {e}")

                if attempt == max_attempts:
                    break
                continue

            # Success case
            if execution_data and execution_data.get("success"):
                if attempt > 1:
                    logger.info(
                        f"Query succeeded on attempt {attempt} after fixing"
                    )
                    attempt_details.append(f"Success on attempt {attempt}")
                else:
                    logger.info("Query succeeded on first attempt")
                break

            # Error case - try to fix the query
            error_details = (
                execution_data.get("error", "Unknown error")
                if execution_data
                else "No response received"
            )
            attempt_details.append(f"Attempt {attempt} failed: {error_details}")
            logger.warning(f"Attempt {attempt} failed: {error_details}")

            # If this is the final attempt, don't try to fix
            if attempt == max_attempts:
                logger.error(f"All {max_attempts} attempts failed")
                break

            # Try to fix the query
            logger.info(f"Attempting to fix query for attempt {attempt + 1}")

            fix_result = await self.query_fixer.acall(
                current_date=get_agent_datetime(),
                original_question=context.current_question,
                failed_query=current_query,
                error_details=error_details,
                schema_info=schema_info,
            )

            # Use the corrected query for the next attempt
            current_query = fix_result.corrected_query.strip()
            if not current_query:
                logger.info(
                    "Unable to generate corrected query, stopping retry attempts"
                )
                attempt_details.append(
                    "Error deemed unfixable: Unable to generate corrected query"
                )
                break

            logger.info(
                f"Query fixed for attempt {attempt + 1}: {fix_result.error_analysis}"
            )
            attempt_details.append(
                f"Fixed for attempt {attempt + 1}: {fix_result.error_analysis}"
            )

        # Check final execution result
        if not execution_data or not execution_data.get("success"):
            error_details = (
                execution_data.get("error", "Unknown error")
                if execution_data
                else "No response received"
            )
            logger.error(f"SQL execution failed after {max_attempts} attempts")
            return AgentPrediction(
                success=False,
                error=f"Query execution failed after {max_attempts} attempts: {error_details}",
                agent_answer=f"SQL execution failed after {max_attempts} attempts: {error_details}",
                sql_query=current_query,
                attempt_details=attempt_details,
                summary=f"SQL query execution failed after {max_attempts} attempts",
                reasoning=generation_reasoning,
                explanation=generation_explanation,
            )

        # Stage 4: Result Analysis
        logger.info("Stage 4: Analyzing SQL results and generating insights")

        query_results = execution_data.get("results", [])
        row_count = execution_data.get("row_count", 0)

        # Format results for analysis (similar to Elasticsearch truncation)
        results_text = json.dumps(
            {
                "row_count": row_count,
                "results": query_results,
                "execution_info": {
                    "query": current_query,
                    "success": True,
                    "attempts": len(attempt_details) if attempt_details else 1,
                },
            },
            indent=2,
        )

        analysis_result = await self.result_analyzer.acall(
            original_question=context.current_question,
            sql_query=current_query,
            query_results=results_text,
            use_case_context=f"{self.use_case.description} - {self.use_case.result_analysis_context}",
        )

        # Create success summary
        success_summary = f"Analyzed {row_count} database records"

        if len(attempt_details) > 1:
            success_attempts = len(
                [d for d in attempt_details if "Success" in d or "Fixed" in d]
            )
            success_summary += f" (succeeded after {success_attempts} attempts)"

        return AgentPrediction(
            success=True,
            agent_answer=analysis_result.answer,
            sql_query=current_query,
            query_results=query_results,
            row_count=row_count,
            execution_data=execution_data,
            attempt_details=attempt_details,
            reasoning=analysis_result.analysis,
            explanation=generation_explanation,
            schema_info=schema_info.model_dump() if schema_info else None,
            summary=success_summary,
        )

    async def _handle_schema_discovery(self, context) -> Optional[DatabaseSchemaInfo]:
        """Handle schema discovery with caching logic (similar to original SQLSchemaAgent)"""

        # Check if schema already discovered in previous steps (current planning session)
        for step_result in context.step_results:
            if (
                step_result.get("action") == "sql"
                and step_result["agent_response"].success
            ):
                # Get the structured schema data (schema_info)
                detailed_results = step_result["agent_response"].get_detailed_results()
                schema_info_data = detailed_results.get("schema_info")
                if schema_info_data:
                    logger.info(
                        "Using previously discovered schema information from current session"
                    )
                    # Convert back to DatabaseSchemaInfo object if it's a dict
                    if isinstance(schema_info_data, dict):
                        # Need to convert table data back to TableInfo objects
                        tables_data = schema_info_data.get("tables", [])
                        table_objects = [
                            (
                                TableInfo(**table_data)
                                if isinstance(table_data, dict)
                                else table_data
                            )
                            for table_data in tables_data
                        ]
                        schema_info_data["tables"] = table_objects
                        return DatabaseSchemaInfo(**schema_info_data)
                    elif isinstance(schema_info_data, DatabaseSchemaInfo):
                        return schema_info_data

        # Discover database schema
        logger.info("Discovering database schema...")
        try:
            schema_result = await self.sql_tools.get_database_schema()
            schema_data = json.loads(schema_result)

            if not schema_data.get("success"):
                logger.error(
                    f"Schema discovery failed: {schema_data.get('error', 'Unknown error')}"
                )
                return None

            # Analyze schema for relevance to current question
            # Note: This should be called within a dspy.context() block from the caller
            schema_analysis = await self.schema_analyzer.acall(
                raw_schema=json.dumps(schema_data["tables"], indent=2),
                question_context=context.current_question,
            )

            # Extract schema analysis results and build structured object
            relevant_tables = schema_analysis.relevant_tables
            recommendations = schema_analysis.recommendations
            schema_summary = schema_analysis.schema_summary

            # Parse table information from the relevant_tables description
            table_info_parsed = self._parse_table_information(
                relevant_tables, schema_data.get("tables", {})
            )

            # Build TableInfo objects with descriptions and filtered schemas
            table_info_objects = []
            for table_name, description in table_info_parsed.items():
                if table_name in schema_data.get("tables", {}):
                    table_info = TableInfo(
                        name=table_name,
                        description=description,
                        table_schema=schema_data["tables"][table_name],
                    )
                    table_info_objects.append(table_info)

            # Create comprehensive schema info object
            comprehensive_schema_info = DatabaseSchemaInfo(
                summary=schema_summary,
                recommendations=recommendations,
                tables=table_info_objects,
            )

            logger.info(
                f"Successfully analyzed database schema - found {schema_data.get('table_count', 0)} total tables, {len(table_info_objects)} relevant tables"
            )

            return comprehensive_schema_info

        except Exception as e:
            logger.error(f"Error in schema discovery: {e}")
            return None

    def _parse_table_information(
        self, relevant_tables: str, available_tables: dict
    ) -> dict[str, str]:
        """Parse table names and descriptions from the relevant_tables string output.

        Returns a dictionary mapping table names to their descriptions, but only
        for tables that actually exist in the database schema.
        """
        table_info = {}

        # Split into lines and process each
        lines = relevant_tables.split("\n")
        current_table = None
        current_description = []

        # Get list of actual table names from schema for validation
        actual_table_names = set(available_tables.keys())

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Look for table names that exist in the actual schema
            found_table = None
            for table_name in actual_table_names:
                # Check if this line mentions a real table name
                if table_name in line:
                    # Additional checks to ensure it's actually referring to the table
                    # (starts with bullet, colon, or is prominently mentioned)
                    if (
                        line.startswith("-")
                        or line.startswith("*")
                        or line.startswith(table_name)
                        or f" {table_name}" in line
                        or ":" in line
                        or table_name.upper() in line.upper()
                    ):
                        found_table = table_name
                        break

            if found_table:
                # Save previous table if exists
                if current_table and current_description:
                    table_info[current_table] = " ".join(current_description).strip()

                # Start new table
                current_table = found_table
                # Clean up the line to extract description
                clean_line = line
                for char in ["-", "*", ":", "•"]:
                    clean_line = clean_line.replace(char, "")
                clean_line = clean_line.replace(found_table, "").strip()
                current_description = [clean_line] if clean_line else []
            else:
                # Continue building description for current table
                if current_table:
                    current_description.append(line)

        # Save the last table
        if current_table and current_description:
            table_info[current_table] = " ".join(current_description).strip()

        # Fallback: if no tables were parsed but we have text, try a different approach
        if not table_info and relevant_tables.strip():
            # Look for any mentions of actual table names anywhere in the text
            for table_name in actual_table_names:
                if table_name in relevant_tables:
                    # Extract surrounding context as description
                    sentences = relevant_tables.replace("\n", " ").split(".")
                    for sentence in sentences:
                        if table_name in sentence:
                            clean_desc = sentence.strip()
                            if clean_desc:
                                table_info[table_name] = clean_desc
                            break

        # Final fallback: if still no tables found, create basic entries for commonly named tables
        if not table_info:
            logger.warning("Could not parse any table information from relevant_tables")
            # Look for common table patterns
            for table_name in actual_table_names:
                if any(
                    keyword in table_name.lower()
                    for keyword in ["data", "log", "event", "record"]
                ):
                    table_info[table_name] = (
                        f"Table containing {table_name.replace('_', ' ').lower()} information"
                    )
                    if len(table_info) >= 5:  # Limit fallback entries
                        break

        logger.info(f"Parsed {len(table_info)} tables from relevant_tables description")
        return table_info

    def _contains_forbidden_join(self, query: str) -> bool:
        """Check if query contains forbidden JOIN operations between tags and telemetry tables.

        This is a safety validation to detect if the LLM generates a JOIN query despite
        the forced two-step workflow that pre-fetches tag metadata.

        Args:
            query: The SQL query to validate

        Returns:
            True if the query contains a forbidden JOIN between tags and tags_telemetry_* tables
        """
        if not query:
            return False

        query_lower = query.lower()

        # Check if query contains JOIN keyword
        if "join" not in query_lower:
            return False

        # Check if both tags and telemetry tables are referenced
        has_tags_table = "from tags" in query_lower or "join tags" in query_lower

        # Check for any telemetry table reference
        telemetry_types = ["floats", "doubles", "ints", "big_ints", "booleans", "strings", "datetimes", "bytestrings"]
        has_telemetry_table = any(
            f"tags_telemetry_{type_}" in query_lower
            for type_ in telemetry_types
        )

        # If both are present with a JOIN, it's forbidden
        if has_tags_table and has_telemetry_table:
            logger.warning(
                f"Forbidden JOIN detected: Query references both 'tags' table and telemetry tables with JOIN"
            )
            return True

        return False
