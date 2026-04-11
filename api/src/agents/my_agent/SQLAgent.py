import json
import os

from langchain_core.prompts import ChatPromptTemplate
from src.utilities.config_loader import load_json_config
from langchain_core.output_parsers import JsonOutputParser
from src.agents.my_agent.DatabaseManager import DatabaseManager
from src.agents.my_agent.LLMManager import LLMManager
from src.agents.my_agent.TagMapper import TagMapper
from src.agents.my_agent.logger import agent_logger as log


class SQLAgent:
    def __init__(self):
        self.db_manager = DatabaseManager()
        self.llm_manager = LLMManager()

        # Load tag mapping config path from sql-agent-config.json
        tag_mapping_config_path = self._get_tag_mapping_config_path()
        self.tag_mapper = TagMapper(config_path=tag_mapping_config_path)

    def _get_tag_mapping_config_path(self) -> str:
        """
        Load the tag mapping config path from sql-agent-config.json.
        Falls back to TAG_MAPPING_CONFIG_PATH env if config cannot be loaded.
        """
        try:
            from src.app_config.environment import SQL_AGENT_CONFIG_PATH, TAG_MAPPING_CONFIG_PATH

            config_file_path = SQL_AGENT_CONFIG_PATH

            config = load_json_config(config_file_path)

            # Extract path from useCases.industrial_sensors.domainKnowledgeFromFile.path
            use_case = config.get("useCase", "industrial_sensors")
            domain_knowledge_path = (
                config.get("useCases", {})
                .get(use_case, {})
                .get("domainKnowledgeFromFile", {})
                .get("path", "")
            )

            if domain_knowledge_path:
                # Path in config is relative to api/ cwd
                if os.path.exists(domain_knowledge_path):
                    log.info(f"Loaded tag mapping config path from sql-agent-config.json: {domain_knowledge_path}")
                    return domain_knowledge_path
            return TAG_MAPPING_CONFIG_PATH

        except FileNotFoundError:
            log.warning("sql-agent-config.json not found, using TAG_MAPPING_CONFIG_PATH")
            return TAG_MAPPING_CONFIG_PATH
        except (json.JSONDecodeError, KeyError) as e:
            log.warning(f"Error parsing sql-agent-config.json: {e}, using TAG_MAPPING_CONFIG_PATH")
            return TAG_MAPPING_CONFIG_PATH

    def resolve_tags(self, state: dict) -> dict:
        """
        Resolve human-readable tag names to database tag paths.
        This step runs first to identify and map tag references in the user's question.
        Uses intelligent word-level matching to find relevant tags.
        """
        log.step_start("resolve_tags", 0)

        question = state["question"]
        log.input("User Question", question)

        # Resolve tags in the question using word-based matching
        modified_question, resolved_tags = self.tag_mapper.resolve_tags_in_question(
            question
        )

        if resolved_tags:
            log.info(f"Found {len(resolved_tags)} tag references in the question:")
            for tag in resolved_tags:
                matched_words = tag.get('matched_words', [])
                log.info(
                    f"  '{tag['human_name']}' ({tag['tag_path']}) "
                    f"- confidence: {tag['score']:.0%}, matched: {matched_words}"
                )

            # Create enriched question with tag context
            tag_context = self.tag_mapper.get_tag_context_for_llm(resolved_tags)
            enriched_question = question + tag_context
            log.output("Enriched Question", enriched_question)
        else:
            log.info("No tag references found in the question")
            enriched_question = question

        log.step_end("resolve_tags")

        return {
            "resolved_tags": resolved_tags,
            "enriched_question": enriched_question,
        }

    def parse_question(self, state: dict) -> dict:
        """Parse user question and identify relevant tables and columns."""
        log.step_start("parse_question", 1)

        # Use enriched question if available (with tag context)
        question = state.get("enriched_question", state["question"])
        log.input("User Question", question)

        log.db_call("Fetching database schema")
        schema = self.db_manager.get_schema()
        log.info(f"Schema retrieved ({len(schema)} characters)")

        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    """You are a data analyst that can help summarize SQL tables and parse user questions about a database.
Given the question and database schema, identify the relevant tables and columns. 
If the question is not relevant to the database or if there is not enough information to answer the question, set is_relevant to false.

Your response should be in the following JSON format:
{{
    "is_relevant": boolean,
    "relevant_tables": [
        {{
            "table_name": string,
            "columns": [string],
            "noun_columns": [string]
        }}
    ]
}}

The "noun_columns" field should contain only the columns that are relevant to the question and contain nouns or names, for example, the column "Artist name" contains nouns relevant to the question "What are the top selling artists?", but the column "Artist ID" is not relevant because it does not contain a noun. Do not include columns that contain numbers.
""",
                ),
                (
                    "human",
                    "===Database schema:\n{schema}\n\n===User question:\n{question}\n\nIdentify relevant tables and columns:",
                ),
            ]
        )

        output_parser = JsonOutputParser()
        
        log.llm_call("Identifying relevant tables and columns")
        response = self.llm_manager.invoke(prompt, schema=schema, question=question)
        parsed_response = output_parser.parse(response)

        log.output("Parsed Question", parsed_response)
        log.step_end("parse_question")

        return {"parsed_question": parsed_response}

    def get_unique_nouns(self, state: dict) -> dict:
        """Find unique nouns in relevant tables and columns."""
        log.step_start("get_unique_nouns", 2)

        parsed_question = state["parsed_question"]
        resolved_tags = state.get("resolved_tags", [])

        # If we have resolved tags, we can skip the expensive noun lookup
        # and just provide the resolved tag paths
        if resolved_tags:
            unique_nouns = [tag["tag_path"] for tag in resolved_tags]
            log.info(f"Using {len(unique_nouns)} resolved tag paths (skipping DB lookup)")
            log.output("Unique Nouns (from resolved tags)", unique_nouns)
            log.step_end("get_unique_nouns")
            return {"unique_nouns": unique_nouns}

        if not parsed_question["is_relevant"]:
            log.warning("Question not relevant to database")
            log.step_end("get_unique_nouns")
            return {"unique_nouns": []}

        unique_nouns = set()
        for table_info in parsed_question["relevant_tables"]:
            table_name = table_info["table_name"]
            noun_columns = table_info["noun_columns"]
            
            if noun_columns:
                # Use double quotes for PostgreSQL identifiers
                column_names = ", ".join(f'"{col}"' for col in noun_columns)
                query = f'SELECT DISTINCT {column_names} FROM "{table_name}"'
                log.sql(query)
                log.db_call(f"Fetching unique nouns from {table_name}")
                results = self.db_manager.execute_query(query)
                for row in results:
                    unique_nouns.update(str(value) for value in row if value)

        unique_nouns_list = list(unique_nouns)
        log.output(
            "Unique Nouns",
            unique_nouns_list[:20]
            if len(unique_nouns_list) > 20
            else unique_nouns_list,
        )
        if len(unique_nouns_list) > 20:
            log.info(f"... and {len(unique_nouns_list) - 20} more nouns")
        log.step_end("get_unique_nouns")

        return {"unique_nouns": unique_nouns_list}

    def generate_sql(self, state: dict) -> dict:
        """Generate SQL query based on parsed question and unique nouns."""
        log.step_start("generate_sql", 3)

        # Use enriched question if available
        question = state.get("enriched_question", state["question"])
        parsed_question = state["parsed_question"]
        unique_nouns = state["unique_nouns"]
        resolved_tags = state.get("resolved_tags", [])

        log.input("Question", question)
        log.input("Parsed Question", parsed_question)
        log.input("Unique Nouns Count", len(unique_nouns))
        log.input("Resolved Tags", resolved_tags)

        if not parsed_question["is_relevant"]:
            log.warning("Question not relevant - skipping SQL generation")
            log.step_end("generate_sql")
            return {"sql_query": "NOT_RELEVANT", "is_relevant": False}
    
        log.db_call("Fetching schema for SQL generation")
        schema = self.db_manager.get_schema()

        # Build tag mapping context for the prompt
        tag_mapping_context = ""
        if resolved_tags:
            tag_mapping_context = "\n\n===Tag Name Mappings (IMPORTANT - use ALL these tag paths in SQL):\n"
            tag_paths = []
            for tag in resolved_tags:
                tag_mapping_context += (
                    f"- '{tag['human_name']}' -> tag_path: '{tag['tag_path']}'\n"
                )
                tag_paths.append(tag['tag_path'])
            
            tag_mapping_context += f"\nCRITICAL: You MUST include ALL {len(resolved_tags)} tags in your query!\n"
            tag_mapping_context += f"Use: WHERE \"tags\".\"name\" IN ({', '.join([repr(p) for p in tag_paths])})\n"
            tag_mapping_context += "Include the tag name in the SELECT to differentiate the series.\n"

        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    """
You are an AI assistant that generates SQL queries for PostgreSQL/TimescaleDB based on user questions, database schema, and unique nouns found in the relevant tables. Generate a valid SQL query to answer the user's question.

IMPORTANT: Use PostgreSQL syntax. Use double quotes for table and column names (e.g., "column_name"), NOT backticks.

CRITICAL FOR TAG QUERIES: 
- When users refer to tags, sensors, or measurements by human-readable names, you MUST use the resolved tag_path provided in the Tag Name Mappings section.
- The "tags" table has a "name" column that stores the tag_path (e.g., 'MCP_PLC/AI/CLEARWELL_1').
- Always use the tag_path value in WHERE clauses, not the human-readable name.

CRITICAL FOR TIME-SERIES DATA - ALWAYS AGGREGATE:
- The database stores telemetry data at very high frequency (every few seconds).
- NEVER return raw timestamps - ALWAYS aggregate using DATE_TRUNC.
- Use DATE_TRUNC('hour', T."timestamp") for time-series plots (gives 24 data points per day).
- Use DATE_TRUNC('day', T."timestamp") for longer periods (more than 7 days).
- Always use AVG(), MIN(), MAX() etc. with GROUP BY for aggregation.
- This prevents returning millions of rows and keeps visualizations readable.

If there is not enough information to write a SQL query, respond with "NOT_ENOUGH_INFO".

Here are some examples:

1. Hourly average readings for a tag over last 7 days (time-series):
Answer: SELECT DATE_TRUNC('hour', T."timestamp") AS "time", AVG(T."value") AS "avg_value" FROM "tags" INNER JOIN "tags_telemetry_floats" AS T ON "tags"."id" = T."tag_id" WHERE "tags"."name" = 'MCP_PLC/AI/CLEARWELL_1' AND T."timestamp" >= NOW() - interval '7 days' GROUP BY "time" ORDER BY "time"

2. Daily average readings for a tag over past month:
Answer: SELECT DATE_TRUNC('day', T."timestamp")::date AS "day", AVG(T."value") AS "avg_value" FROM "tags" INNER JOIN "tags_telemetry_floats" AS T ON "tags"."id" = T."tag_id" WHERE "tags"."name" = 'MCP_PLC/AI/CLEARWELL_1' AND T."timestamp" >= NOW() - interval '1 month' GROUP BY "day" ORDER BY "day"

3. MULTIPLE TAGS - Compare two or more tags on the same graph (IMPORTANT - always include tag name):
Answer: SELECT DATE_TRUNC('hour', T."timestamp") AS "time", "tags"."name" AS "tag_name", AVG(T."value") AS "avg_value" FROM "tags" INNER JOIN "tags_telemetry_floats" AS T ON "tags"."id" = T."tag_id" WHERE "tags"."name" IN ('TAG_PATH_1', 'TAG_PATH_2') AND T."timestamp" >= NOW() - interval '7 days' GROUP BY "time", "tags"."name" ORDER BY "time", "tag_name"

CRITICAL FOR MULTIPLE TAGS: When Tag Name Mappings contains more than 1 tag, you MUST:
- Use WHERE "tags"."name" IN ('path1', 'path2', ...) to include ALL tags
- Include "tags"."name" AS "tag_name" in SELECT to identify which series each row belongs to
- Group by both time AND tag name

4. Daily min/max/avg for a tag over past month:
Answer: SELECT DATE_TRUNC('day', T."timestamp")::date AS "day", AVG(T."value") AS "avg", MIN(T."value") AS "min", MAX(T."value") AS "max" FROM "tags" INNER JOIN "tags_telemetry_floats" AS T ON "tags"."id" = T."tag_id" WHERE "tags"."name" = 'MCP_PLC/AI/CLEARWELL_1' AND T."timestamp" >= NOW() - interval '1 month' GROUP BY "day" ORDER BY "day"

THE RESULTS SHOULD ONLY BE IN THE FOLLOWING FORMAT, SO MAKE SURE TO ONLY GIVE TWO OR THREE COLUMNS:
[[x, y]]
or 
[[label, x, y]]
             
For questions like "plot a distribution of the fares for men and women", count the frequency of each fare and plot it. The x axis should be the fare and the y axis should be the count of people who paid that fare.
SKIP ALL ROWS WHERE ANY COLUMN IS NULL or empty string.
Just give the query string. Do not format it. Make sure to use the correct spellings of nouns as provided in the unique nouns list. All the table and column names should be enclosed in double quotes for PostgreSQL compatibility.
""",
                ),
                (
                    "human",
                    """===Database schema:
{schema}

===User question:
{question}
{tag_mapping_context}
===Relevant tables and columns:
{parsed_question}

===Unique nouns in relevant tables:
{unique_nouns}

Generate SQL query string""",
                ),
            ]
        )

        log.llm_call("Generating SQL query")
        response = self.llm_manager.invoke(
            prompt,
            schema=schema,
            question=question,
            tag_mapping_context=tag_mapping_context,
            parsed_question=parsed_question,
            unique_nouns=unique_nouns,
        )
        
        if response.strip() == "NOT_ENOUGH_INFO":
            log.warning("Not enough info to generate SQL")
            log.step_end("generate_sql")
            return {"sql_query": "NOT_RELEVANT"}
        else:
            log.output("Generated SQL Query", response.strip())
            log.step_end("generate_sql")
            return {"sql_query": response}

    def validate_and_fix_sql(self, state: dict) -> dict:
        """Validate and fix the generated SQL query."""
        log.step_start("validate_and_fix_sql", 4)

        sql_query = state["sql_query"]
        log.input("SQL Query to Validate", sql_query)

        if sql_query == "NOT_RELEVANT":
            log.warning("Query is NOT_RELEVANT - skipping validation")
            log.step_end("validate_and_fix_sql")
            return {"sql_query": "NOT_RELEVANT", "sql_valid": False}
        
        log.db_call("Fetching schema for validation")
        schema = self.db_manager.get_schema()

        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    """
You are an AI assistant that validates and fixes SQL queries for PostgreSQL/TimescaleDB. Your task is to:
1. Check if the SQL query is valid PostgreSQL syntax.
2. Ensure all table and column names are correctly spelled and exist in the schema. All table and column names should be enclosed in double quotes (not backticks).
3. If there are any issues, fix them and provide the corrected SQL query.
4. If no issues are found, return the original query.

Respond in JSON format with the following structure. Only respond with the JSON:
{{
    "valid": boolean,
    "issues": string or null,
    "corrected_query": string
}}
""",
                ),
                (
                    "human",
                    """===Database schema:
{schema}

===Generated SQL query:
{sql_query}

Respond in JSON format with the following structure. Only respond with the JSON:
{{
    "valid": boolean,
    "issues": string or null,
    "corrected_query": string
}}

For example:
1. {{
    "valid": true,
    "issues": null,
    "corrected_query": "None"
}}
             
2. {{
    "valid": false,
    "issues": "Column USERS does not exist",
    "corrected_query": "SELECT * FROM \"users\" WHERE \"age\" > 25"
}}

3. {{
    "valid": false,
    "issues": "Column names and table names should be enclosed in double quotes for PostgreSQL",
    "corrected_query": "SELECT * FROM \"gross_income\" WHERE \"age\" > 25"
}}
             
""",
                ),
            ]
        )

        output_parser = JsonOutputParser()
        log.llm_call("Validating and fixing SQL query")
        response = self.llm_manager.invoke(prompt, schema=schema, sql_query=sql_query)
        result = output_parser.parse(response)

        log.output("Validation Result", result)

        if result["valid"] and result["issues"] is None:
            log.info("SQL query is valid - no changes needed")
            log.step_end("validate_and_fix_sql")
            return {"sql_query": sql_query, "sql_valid": True}
        else:
            log.warning(f"SQL issues found: {result['issues']}")
            log.info(f"Corrected query: {result['corrected_query']}")
            log.step_end("validate_and_fix_sql")
            return {
                "sql_query": result["corrected_query"],
                "sql_valid": result["valid"],
                "sql_issues": result["issues"],
            }

    def execute_sql(self, state: dict) -> dict:
        """Execute SQL query and return results with column names."""
        log.step_start("execute_sql", 5)

        query = state["sql_query"]
        log.input("SQL Query", query)
        
        if query == "NOT_RELEVANT":
            log.warning("Query is NOT_RELEVANT - skipping execution")
            log.step_end("execute_sql")
            return {"results": "NOT_RELEVANT", "column_names": []}

        try:
            log.db_call("Executing SQL query")
            log.sql(query)
            # Use execute_query_with_columns to get column names
            column_names, results = self.db_manager.execute_query_with_columns(query)
            log.info(f"Column names: {column_names}")
            log.output("Query Results", results[:10] if len(results) > 10 else results)
            if len(results) > 10:
                log.info(
                    f"... and {len(results) - 10} more rows (total: {len(results)})"
                )
            log.step_end("execute_sql")
            return {"results": results, "column_names": column_names}
        except Exception as e:
            log.error(f"Query execution failed: {str(e)}")
            log.step_end("execute_sql")
            return {"error": str(e), "column_names": []}

    def format_results(self, state: dict) -> dict:
        """Format query results into a human-readable response."""
        log.step_start("format_results", 6)

        question = state["question"]
        
        # Handle error case from execute_sql
        if "error" in state and state.get("error"):
            error_msg = state["error"]
            log.error(f"Cannot format results due to previous error: {error_msg}")
            log.step_end("format_results")
            return {
                "answer": f"I encountered an error while executing the query: {error_msg}. Please try again.",
                "results": []
            }
        
        results = state.get("results", [])

        log.input("Question", question)
        log.input(
            "Results",
            results[:5] if isinstance(results, list) and len(results) > 5 else results,
        )

        if not results:
            log.warning("No results returned from query")
            log.step_end("format_results")
            return {
                "answer": "The query returned no results. Please try a different query or check if data exists for the specified criteria."
            }

        if results == "NOT_RELEVANT":
            log.warning("Results are NOT_RELEVANT")
            log.step_end("format_results")
            return {
                "answer": "Sorry, I can only give answers relevant to the database."
            }

        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are an AI assistant that formats database query results into a human-readable response. Give a conclusion to the user's question based on the query results. Do not give the answer in markdown format. Only give the answer in one line.",
                ),
                (
                    "human",
                    "User question: {question}\n\nQuery results: {results}\n\nFormatted response:",
                ),
            ]
        )

        log.llm_call("Formatting results into human-readable answer (using flash model)")
        response = self.llm_manager.invoke_flash(prompt, question=question, results=results)

        log.output("Formatted Answer", response)
        log.step_end("format_results")

        return {"answer": response}

    def choose_visualization(self, state: dict) -> dict:
        """Choose an appropriate visualization for the data."""
        log.step_start("choose_visualization", 7)

        question = state["question"]
        results = state.get("results", [])
        sql_query = state.get("sql_query", "")

        log.input("Question", question)
        log.input("SQL Query", sql_query)
        log.input(
            "Results Sample",
            results[:3] if isinstance(results, list) and len(results) > 3 else results,
        )

        # Handle error case or empty results
        if "error" in state and state.get("error"):
            log.warning("Previous error - no visualization")
            log.step_end("choose_visualization")
            return {
                "visualization": "none",
                "visualization_reason": "No visualization due to query error.",
            }

        if not results or results == "NOT_RELEVANT":
            log.warning("No results or NOT_RELEVANT - no visualization")
            log.step_end("choose_visualization")
            return {
                "visualization": "none",
                "visualization_reason": "No visualization needed - no data available.",
            }

        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    """
You are an AI assistant that recommends appropriate data visualizations. Based on the user's question, SQL query, and query results, suggest the most suitable type of graph or chart to visualize the data. If no visualization is appropriate, indicate that.

Available chart types and their use cases:
- Bar Graphs: Best for comparing categorical data or showing changes over time when categories are discrete and the number of categories is more than 2. Use for questions like "What are the sales figures for each product?" or "How does the population of cities compare? or "What percentage of each city is male?"
- Horizontal Bar Graphs: Best for comparing categorical data or showing changes over time when the number of categories is small or the disparity between categories is large. Use for questions like "Show the revenue of A and B?" or "How does the population of 2 cities compare?" or "How many men and women got promoted?" or "What percentage of men and what percentage of women got promoted?" when the disparity between categories is large.
- Scatter Plots: Useful for identifying relationships or correlations between two numerical variables or plotting distributions of data. Best used when both x axis and y axis are continuous. Use for questions like "Plot a distribution of the fares (where the x axis is the fare and the y axis is the count of people who paid that fare)" or "Is there a relationship between advertising spend and sales?" or "How do height and weight correlate in the dataset? Do not use it for questions that do not have a continuous x axis."
- Pie Charts: Ideal for showing proportions or percentages within a whole. Use for questions like "What is the market share distribution among different companies?" or "What percentage of the total revenue comes from each product?"
- Line Graphs: Best for showing trends and distributionsover time. Best used when both x axis and y axis are continuous. Used for questions like "How have website visits changed over the year?" or "What is the trend in temperature over the past decade?". Do not use it for questions that do not have a continuous x axis or a time based x axis.

Consider these types of questions when recommending a visualization:
1. Aggregations and Summarizations (e.g., "What is the average revenue by month?" - Line Graph)
2. Comparisons (e.g., "Compare the sales figures of Product A and Product B over the last year." - Line or Column Graph)
3. Plotting Distributions (e.g., "Plot a distribution of the age of users" - Scatter Plot)
4. Trends Over Time (e.g., "What is the trend in the number of active users over the past year?" - Line Graph)
5. Proportions (e.g., "What is the market share of the products?" - Pie Chart)
6. Correlations (e.g., "Is there a correlation between marketing spend and revenue?" - Scatter Plot)

Provide your response in the following format:
Recommended Visualization: [Chart type or "None"]. ONLY use the following names: bar, horizontal_bar, line, pie, scatter, none
Reason: [Brief explanation for your recommendation]
""",
                ),
                (
                    "human",
                    """
User question: {question}
SQL query: {sql_query}
Query results: {results}

Recommend a visualization:""",
                ),
            ]
        )

        log.llm_call("Choosing appropriate visualization (using flash model)")
        response = self.llm_manager.invoke_flash(
            prompt, question=question, sql_query=sql_query, results=results
        )
        
        log.info(f"LLM Response: {response}")

        lines = response.split("\n")
        visualization = lines[0].split(": ")[1] if ": " in lines[0] else "none"
        reason = (
            lines[1].split(": ")[1]
            if len(lines) > 1 and ": " in lines[1]
            else "Unable to determine reason"
        )

        log.output("Chosen Visualization", visualization)
        log.output("Reason", reason)
        log.step_end("choose_visualization")

        return {"visualization": visualization, "visualization_reason": reason}
