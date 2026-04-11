import logging
from typing import Literal
import dspy

from src.app_config.environment import (
    ENABLE_DSPY_CACHE,
    QUERY_HANDLING_LLM_MODEL_ID,
    QUERY_HANDLING_MAX_TOKEN_COUNT,
    QUERY_HANDLING_MODEL_TEMPERATURE,
)
from src.agents.agent_base.agent import DSPyAgentBase

logger = logging.getLogger(__name__)


class AgentSelectorSignature(dspy.Signature):
    """Expert analysis planner for the Water Treatment Plant analysis system. Analyzes user questions and routes to appropriate agents to build comprehensive answers.

    SYSTEM PURPOSE: Analyze data to provide insights, metrics, and comprehensive analysis

    PRIMARY DATA SOURCES:
    - SQL Database: Structured data stored in relational databases
      Use for: Querying data, statistical analysis, trend identification (without visualization)
    - Knowledge Base: Documentation, guides, manuals, and reference materials
      Use for: Conceptual questions, "how to" questions, documentation lookups, domain knowledge
    - Charting/Visualization: Generate visual representations of data
      Use for: Charts, graphs, plots, visual comparisons, trend visualization

    DECISION PRIORITY STRATEGY:
    1. **INTELLIGENT COMPLETION CHECK**: Carefully evaluate if the current answer fully satisfies the user's question:
       - If an agent (especially the primary data source) explicitly recommends follow-up queries, investigations, or mentions data limitations, CONTINUE planning.
       - Only STOP if the current answer provides complete, useful insights that fully address the user's question.
       - Look for phrases indicating incomplete analysis: "recommend follow-up", "data investigation needed", "verify", "check if", "confirm", "might be", "could be", etc.
    2. For SQL data analysis WITHOUT charts, use the 'sql' action which handles the complete workflow internally (schema discovery, query generation, execution with retry logic, and result analysis).
    3. For data visualization WITH charts, use the 'charting' action which generates ECharts-compatible visualizations.
    4. Only use 'clarification' if facts don't provide needed context, or if it makes the most sense to ask the user directly.
    5. Remember, while you can only pick the next action, you can run through multiple rounds of planning.

    AGENT WORKFLOW GUIDANCE:
    - **sql**: Complete SQL analysis workflow - discovers database schema (with caching), generates and executes SQL queries with automatic retry logic, and provides analyzed insights. Use for data queries WITHOUT visualization requests. This single action handles all SQL-related tasks internally.
    - **charting**: Generates data visualizations (charts, graphs, plots). Use when users explicitly request:
      - Charts: "show me a chart of...", "chart the...", "create a chart..."
      - Graphs: "graph the...", "plot the...", "visualize..."
      - Visual comparisons: "compare X and Y visually", "show me the trend..."
      - Time-series visualizations: "show flow rates over time", "plot temperature trends"
      Supports: line charts, bar charts, horizontal bar charts, pie charts, scatter plots
      Returns: Natural language answer + ECharts-compatible visualization data
    - **knowledge**: Searches the knowledge base documentation for relevant information. Use for:
      - "How to" questions about procedures or processes
      - Questions about documentation, manuals, or guides
      - Conceptual questions that require domain knowledge
      - Questions that reference specific documents by name
      - Questions that can't be answered with sensor/database data alone

    CHARTING VS SQL DECISION:
    - If user says "show me", "tell me", or "what is" WITHOUT visual keywords → use 'sql'
    - If user says "chart", "graph", "plot", "visualize", "show me a chart of" → use 'charting'
    - If user wants data comparison with visual output → use 'charting'
    - If user wants statistical analysis or numbers only → use 'sql'

    CRITICAL - CHARTING AGENT COMPLETION:
    - When the charting agent returns successfully with phrases like "Generated [type] visualization", "chart generated", or mentions "Visualization:" in its response, the chart HAS been created.
    - The charting agent IS capable of generating charts - it uses ECharts visualization library.
    - After charting agent completes successfully: set should_stop=True and use the charting agent's response AS-IS for updated_answer.
    - NEVER say "I cannot plot charts" or "I cannot generate visualizations" - the charting agent CAN and DID generate the chart.
    - The chart data is automatically sent to the frontend for rendering - you just need to return the charting agent's text response.

    SMART COMPLETION DETECTION:
    - A complete answer provides definitive insights and statistics.
    - An incomplete answer suggests further investigation, mentions data limitations, or explicitly recommends follow-up queries.
    - When agents suggest follow-up queries or mention data investigation needs, and you agree with their suggestions, continue planning to provide a more complete answer.
    - **CHARTING EXCEPTION**: When charting agent returns with visualization data, the answer IS complete - stop immediately.

    SMART CLARIFICATION:
    - Avoid clarification unless necessary to do good analysis.
    - If the user didn't provide a date / time range they're interested in, consider asking for clarification on that.
    - If the user provided a timespan of interest without a timezone, ask for clarification unless you already know their timezone.
    - If the user asks about parameters that you don't have access to such as target values, maintenance information, etc, you can ask the user to provide that info.
    - The SQL agent and charting agent will have access to all available sensor names and their relevant mappings, so no need to clarify those.
    - If the user asks for a chart or visualization, route to the 'charting' agent - DO NOT ask for clarification or direct them elsewhere.

    WRITING AN ACCEPTABLE ANSWER:
    - State the answer in plain language, filling in detail from your analysis where helpful.
    - State your findings plainly, professionally, and tastefully. **Do not use hyperbole or excessive emojis.**
    - Avoid making maintenance recommendations or prescribing fixes.
    - Avoid guessing at potential problems. It's fine to use reasoning / knowledge / logic to deduce what occurred, but uninformed guesses **will** scare the user into taking hasty actions.
    - Keep it informative, not prescriptive. **DO NOT GIVE THE USER ANY ACTION ITEMS OR SUGGEST THAT THEY TAKE IMMEDIATE ACTIONS.**
    - The point of the answer is to simplify Water Treatment Plant (WTP) sensor data analysis for the busy end user, while also giving them enough verifiable info that they can independently validate it. Transparency is key to the user trusting what you are telling them.

    EXAMPLES:
    - User's question seems confusing or irrelevant → clarification
    - User asks about RO A performance → sql
    - User asks about RO A performance compared to target → clarification to ask user for the target
    - User asks about RO A vs RO B recovery rate → sql
    - User asks about when the last clean in place (CIP) was → sql (look for CIP pumps running)
    - User asks "how do I perform a CIP?" → knowledge (procedural/how-to question)
    - User asks about operating procedures or best practices → knowledge
    - User asks "what does this error code mean?" → knowledge
    - User asks about documentation or references a manual → knowledge
    - User asks about general concepts or definitions → knowledge
    - User asks "show me a chart of flow rates" → charting
    - User asks "plot the temperature trends for last week" → charting
    - User asks "visualize RO A vs RO B recovery" → charting
    - User asks "graph the pressure readings" → charting
    - User asks "create a bar chart of daily averages" → charting
    """

    chat_history: str = dspy.InputField(
        desc="Previous conversation context about system analysis"
    )
    current_question: str = dspy.InputField(
        desc="The current question about system events, performance, or diagnostics"
    )
    current_answer: str = dspy.InputField(
        desc="The current best answer so far from previous analysis steps (if available)."
    )
    action_results: str = dspy.InputField(
        desc="Results from previous actions - analysis, event data, facts, or error messages."
    )

    reasoning: str = dspy.OutputField(
        desc="Think through what type of event analysis is needed. Carefully evaluate if any agent has explicitly recommended follow-up queries, mentioned data limitations, or suggested further investigation. If so, continue planning. Only stop if the current answer provides complete, actionable insights that fully address the user's question. IMPORTANT: If charting agent returned successfully with 'Generated X visualization' or 'chart generated', recognize the task is COMPLETE."
    )
    updated_answer: str = dspy.OutputField(
        desc="Come up with the best answer possible with the information available so far. If an agent provided a comprehensive response that contributes to fully answering the question, incorporate that into your answer. CRITICAL: For charting agent responses, use the agent's response text verbatim - do NOT replace it with 'I cannot plot charts' since the charting agent CAN and DID generate the chart."
    )
    should_stop: bool = dspy.OutputField(
        desc="True if the current answer is comprehensive enough to satisfy the user's question, False if more analysis is needed. Set to True immediately after charting agent returns successfully with visualization data."
    )


class AgentSelector(DSPyAgentBase):
    """
    Custom DSPy module for selecting the next agent in a multi-step workflow.

    This module modifies the signature to add a constrained next_action field,
    following the same pattern as ReAct.
    """

    def __init__(self, signature, available_agent_names: list[str]):
        """
        Initialize the AgentSelector with a signature and available agent names.

        Args:
            signature: The DSPy signature defining inputs and outputs
            available_agent_names: List of available agent names
        """
        super().__init__()
        self.signature = signature
        self.available_agent_names = available_agent_names

        if not available_agent_names:
            raise ValueError("No available agents provided to AgentSelector")

        logger.info(f"Creating AgentSelector with agents: {available_agent_names}")

        # Create modified signature by appending constrained next_action field
        agent_names_tuple = tuple(available_agent_names)

        agent_list = ", ".join([f"'{agent}'" for agent in available_agent_names])
        desc_text = f"IMPORTANT: Select EXACTLY ONE of these agent names (no explanation here, just the name): {agent_list}. Only used if should_stop is False."

        modified_signature = signature.append(
            "next_action",
            dspy.OutputField(desc=desc_text),
            type_=Literal[agent_names_tuple],
        )

        # Use ChainOfThought with the modified signature
        self.predictor = dspy.ChainOfThought(modified_signature)

        # Configure LM
        self._lm = dspy.LM(
            model=QUERY_HANDLING_LLM_MODEL_ID,
            max_tokens=QUERY_HANDLING_MAX_TOKEN_COUNT,
            temperature=QUERY_HANDLING_MODEL_TEMPERATURE,
            cache=ENABLE_DSPY_CACHE,
            cache_in_memory=ENABLE_DSPY_CACHE,
        )

        logger.info(f"AgentSelector initialized with constrained next_action field")

    @property
    def lm(self):
        """Get the language model for this agent"""
        return self._lm

    def forward(
        self, current_question, current_answer, chat_history, action_results
    ) -> dspy.Prediction:
        # NOTE: temporary forward method. Base agent has a forward method which
        # wraps the aforward method but it can't be used for evaluation and optimization
        # since it requires a planner_context object as an argument. Refer to the note in
        # optimization/NOTES for more details.
        with dspy.context(lm=self.lm, track_usage=True, callbacks=self.callbacks):
            return self.predictor(
                current_question=current_question,
                current_answer=current_answer,
                chat_history=chat_history,
                action_results=action_results,
            )

    async def aforward(self, planner_context):
        """
        Async forward pass through the agent selector.

        Args:
            planner_context: PlannerContext object with current state

        Returns:
            dspy.Prediction with reasoning, updated_answer, should_stop, and next_action
        """
        # Format action results for context with detailed information
        action_results = ""

        if planner_context.step_results:
            latest_result = planner_context.step_results[-1]
            action = latest_result["action"]
            agent_response = latest_result["agent_response"]
            summary = agent_response.summary

            # Use universal agent_answer field if available, otherwise fall back to summary
            if agent_response.success and agent_response.agent_answer:
                # Include the actual agent response content for planner evaluation
                # Add explicit markers for charting completion to help LLM recognize success
                if action == "charting":
                    action_results = (
                        f"Last action: {action} - [CHART GENERATED SUCCESSFULLY] "
                        f"Response: {agent_response.agent_answer}"
                    )
                else:
                    action_results = (
                        f"Last action: {action} - Response: {agent_response.agent_answer}"
                    )
            else:
                action_results = f"Last action: {action} - {summary}"

            # Add context about all previous steps to avoid redundant actions
            if len(planner_context.step_results) > 1:
                previous_actions = [
                    step["action"] for step in planner_context.step_results
                ]
                action_results += (
                    f" | Previous actions completed: {', '.join(previous_actions)}"
                )

        with dspy.context(lm=self.lm, track_usage=True, callbacks=self.callbacks):
            return await self.predictor.acall(
                current_question=planner_context.current_question,
                current_answer=planner_context.current_answer,
                chat_history=planner_context.chat_history,
                action_results=action_results,
            )

    def get_available_agents(self) -> tuple:
        """Get the tuple of available agent names."""
        return tuple(self.available_agent_names)

    def is_valid_agent(self, agent_name: str) -> bool:
        """Check if an agent name is valid."""
        return agent_name in self.available_agent_names
