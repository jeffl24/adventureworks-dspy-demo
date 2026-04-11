from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser
from src.agents.my_agent.DatabaseManager import DatabaseManager
from src.agents.my_agent.LLMManager import LLMManager
from src.agents.my_agent.logger import agent_logger as log


class SQLAgent:
    def __init__(self):
        self.db_manager = DatabaseManager()
        self.llm_manager = LLMManager()

    def parse_question(self, state: dict) -> dict:
        """Parse user question and identify relevant tables and columns."""
        log.step_start("parse_question", 1)

        question = state["question"]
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

        if not parsed_question["is_relevant"]:
            log.warning("Question not relevant to database")
            log.step_end("get_unique_nouns")
            return {"unique_nouns": []}

        unique_nouns = set()
        for table_info in parsed_question["relevant_tables"]:
            table_name = table_info["table_name"]
            noun_columns = table_info["noun_columns"]

            if noun_columns:
                # Table names may be schema-qualified (e.g. "sales.customer").
                # Quote each identifier segment independently so we end up
                # with "sales"."customer" rather than "sales.customer".
                quoted_table = ".".join(
                    f'"{segment}"' for segment in table_name.split(".")
                )
                column_names = ", ".join(f'"{col}"' for col in noun_columns)
                query = f'SELECT DISTINCT {column_names} FROM {quoted_table}'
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

        question = state["question"]
        parsed_question = state["parsed_question"]
        unique_nouns = state["unique_nouns"]

        log.input("Question", question)
        log.input("Parsed Question", parsed_question)
        log.input("Unique Nouns Count", len(unique_nouns))

        if not parsed_question["is_relevant"]:
            log.warning("Question not relevant - skipping SQL generation")
            log.step_end("generate_sql")
            return {"sql_query": "NOT_RELEVANT", "is_relevant": False}

        log.db_call("Fetching schema for SQL generation")
        schema = self.db_manager.get_schema()

        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    """
You are an AI assistant that generates SQL queries for the AdventureWorks sales database (PostgreSQL). Adventure Works Cycles is a fictional bicycle-and-accessories retailer. Generate a valid SQL query to answer the user's question about sales performance, products, customers, territories, or salespeople.

IMPORTANT POSTGRES CONVENTIONS:
- All identifiers are lowercase and schema-qualified (e.g. sales.salesorderheader, production.product).
- Use double quotes only when you need to preserve a mixed-case or reserved identifier. For this database lowercase names do not need quoting.
- Use the canonical join paths provided in the Table Relationships section of the schema rather than inventing your own.
- The dataset covers orders from 2011-05-31 through 2014-06-30. Interpret "recent" / "last year" relative to that window, NOT the current calendar date.
- Preferred revenue measure: sum(sod.linetotal). Fall back to sum(soh.subtotal) only if asked for order-level totals, or sum(soh.totaldue) if tax and freight should be included.

CHART-FRIENDLY SHAPE:
- Since the result will be plotted, aggregate into a small, readable number of rows (typically under ~100).
- Use GROUP BY to produce one row per bucket (month, category, territory, salesperson, product, etc.).
- For time-series, bucket with date_trunc('month', soh.orderdate) or date_trunc('quarter', soh.orderdate) depending on the span.
- Order results in a natural way (time ascending for trends, metric descending for rankings) and apply a LIMIT for top-N.

If there is not enough information to write a SQL query, respond with "NOT_ENOUGH_INFO".

Here are some examples:

1. Monthly revenue trend for 2013 (time-series line chart):
Answer: SELECT date_trunc('month', soh.orderdate)::date AS month, SUM(sod.linetotal) AS revenue FROM sales.salesorderheader soh JOIN sales.salesorderdetail sod ON sod.salesorderid = soh.salesorderid WHERE extract(year FROM soh.orderdate) = 2013 GROUP BY month ORDER BY month

2. Top 10 products by revenue (bar chart):
Answer: SELECT p.name AS product, SUM(sod.linetotal) AS revenue FROM sales.salesorderdetail sod JOIN production.product p ON p.productid = sod.productid GROUP BY p.name ORDER BY revenue DESC LIMIT 10

3. Revenue by product category (pie / bar chart):
Answer: SELECT pc.name AS category, SUM(sod.linetotal) AS revenue FROM sales.salesorderdetail sod JOIN production.product p ON p.productid = sod.productid LEFT JOIN production.productsubcategory psc ON psc.productsubcategoryid = p.productsubcategoryid LEFT JOIN production.productcategory pc ON pc.productcategoryid = psc.productcategoryid GROUP BY pc.name ORDER BY revenue DESC

4. Revenue by territory group (bar chart):
Answer: SELECT st."group" AS territory_group, SUM(sod.linetotal) AS revenue FROM sales.salesorderheader soh JOIN sales.salesorderdetail sod ON sod.salesorderid = soh.salesorderid JOIN sales.salesterritory st ON st.territoryid = soh.territoryid GROUP BY st."group" ORDER BY revenue DESC

5. Quarterly order counts over the full dataset (line chart):
Answer: SELECT date_trunc('quarter', soh.orderdate)::date AS quarter, COUNT(*) AS orders FROM sales.salesorderheader soh GROUP BY quarter ORDER BY quarter

THE RESULTS SHOULD BE IN A SHAPE THAT IS EASY TO PLOT. Prefer two or three columns like:
[[x, y]]
or
[[label, x, y]]
(where "label" is a category/series name for grouped charts).

SKIP ALL ROWS WHERE ANY COLUMN IS NULL or empty string.
Just give the query string. Do not format it with markdown fences or trailing semicolons. Use the exact spellings from the unique nouns list.
""",
                ),
                (
                    "human",
                    """===Database schema:
{schema}

===User question:
{question}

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
You are an AI assistant that validates and fixes SQL queries for PostgreSQL (the AdventureWorks sales database). Your task is to:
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
