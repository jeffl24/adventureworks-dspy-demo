"""
ChartingAgent - DSPy-compliant wrapper for the LangGraph-based charting workflow.

This agent generates data visualizations (charts) by:
1. Understanding the user's visualization request
2. Querying the AdventureWorks PostgreSQL database for relevant data
3. Selecting appropriate chart type (line, bar, pie, scatter, horizontal_bar)
4. Formatting data for ECharts rendering

The agent wraps the existing LangGraph workflow in WorkflowManager to make it
compatible with the DSPyAgentBase interface used by the planner.
"""

import asyncio
import time
from typing import Any

import dspy

from src.agents.agent_base.agent import DSPyAgentBase, AgentPrediction
from src.app_config.environment import (
    ENABLE_DSPY_CACHE,
    DEFAULT_LLM_MODEL_ID,
    QUERY_HANDLING_MAX_TOKEN_COUNT,
    QUERY_HANDLING_MODEL_TEMPERATURE,
)

# Import the existing LangGraph workflow
from src.agents.my_agent.WorkflowManager import WorkflowManager


class ChartingAgent(DSPyAgentBase):
    """
    DSPy-compliant wrapper for the LangGraph-based charting agent.

    This agent generates data visualizations (charts) by:
    1. Understanding the user's visualization request
    2. Querying the AdventureWorks PostgreSQL database for relevant data
    3. Selecting appropriate chart type (line, bar, pie, scatter, horizontal_bar)
    4. Formatting data for ECharts rendering

    Use this agent when users explicitly request charts, graphs, plots,
    or visual representations of data.

    Attributes:
        workflow_manager: The LangGraph WorkflowManager instance
        _lm: DSPy language model configuration (for tracing/logging)
    """

    @classmethod
    def get_description(cls) -> str:
        """Get a description of what this agent does for the planner UI."""
        return "Generating data visualization..."

    def __init__(self):
        """Initialize the ChartingAgent with the LangGraph workflow."""
        super().__init__()
        self.workflow_manager = WorkflowManager()

        # Configure LM (used for logging/tracing, actual LLM calls happen in LangGraph)
        self._lm = dspy.LM(
            model=DEFAULT_LLM_MODEL_ID,
            max_tokens=QUERY_HANDLING_MAX_TOKEN_COUNT,
            temperature=QUERY_HANDLING_MODEL_TEMPERATURE,
            cache=ENABLE_DSPY_CACHE,
            cache_in_memory=ENABLE_DSPY_CACHE,
        )

        self.logger.info("ChartingAgent initialized with LangGraph workflow")

    @property
    def data_map(self) -> dict[str, str]:
        """
        Map tool outputs to frontend datum types.

        The charting agent outputs chart data which the frontend renders
        using ECharts library.
        """
        return {
            "chart_generation": "charts",
            "visualization": "charts",
        }

    @property
    def lm(self) -> dspy.LM:
        """Return the LM configuration for this agent."""
        return self._lm

    async def aforward(self, planner_context: Any) -> AgentPrediction:
        """
        Execute the charting workflow asynchronously.

        This method wraps the synchronous LangGraph workflow in an async context
        using run_in_executor to avoid blocking the event loop.

        Args:
            planner_context: PlannerContext object containing:
                - current_question: The user's question/request
                - chat_history: Previous conversation context
                - step_results: Results from previous planning steps
                - session_id: Unique session identifier

        Returns:
            AgentPrediction with:
                - success: Whether chart generation succeeded
                - agent_answer: Natural language response with chart info
                - summary: Brief description of what was generated
                - visualization_type: The type of chart (line, bar, pie, etc.)
                - visualization_reason: Why this chart type was chosen
                - chart_data: ECharts-compatible configuration object
        """
        start_time = time.time()

        try:
            question = planner_context.current_question
            self._log_method_entry("aforward", question=question)

            # Emit status: starting chart generation
            self.emit_status({
                "type": "chart_generation_start",
                "message": "Generating data visualization...",
                "step": "resolve_tags",
                "agent": "charting"
            })

            # Run the LangGraph workflow (sync) in a thread pool executor
            # This prevents blocking the async event loop
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,  # Use default ThreadPoolExecutor
                self.workflow_manager.run_sql_agent,
                question
            )

            # Extract results from the workflow
            answer = result.get("answer", "")
            visualization = result.get("visualization", "none")
            visualization_reason = result.get("visualization_reason", "")
            chart_data = result.get("formatted_data_for_visualization", {})

            # Emit status: chart generated
            self.emit_status({
                "type": "chart_generation_complete",
                "message": f"Generated {visualization} visualization" if visualization != "none" else "Analysis complete (no chart needed)",
                "chart_type": visualization,
                "agent": "charting"
            })

            # Construct agent answer with chart info if visualization was generated
            if visualization and visualization != "none":
                agent_answer = f"{answer}\n\n**Visualization:** {visualization.replace('_', ' ').title()} chart generated.\n**Chart Selection Reason:** {visualization_reason}"
                summary = f"Generated {visualization.replace('_', ' ')} chart visualization with data analysis"
            else:
                agent_answer = answer
                summary = "Data analysis completed without chart visualization"

            duration = time.time() - start_time

            prediction = AgentPrediction.create_success(
                agent_answer=agent_answer,
                summary=summary,
                # Additional data for frontend rendering
                visualization_type=visualization,
                visualization_reason=visualization_reason,
                chart_data=chart_data,
            )

            self._log_method_exit("aforward", result=prediction, duration=duration)
            return prediction

        except Exception as e:
            self._log_error("aforward", e)

            # Emit error status
            self.emit_status({
                "type": "chart_generation_error",
                "message": f"Chart generation failed: {str(e)}",
                "agent": "charting"
            })

            return AgentPrediction.create_error(
                error=f"Chart generation failed: {str(e)}",
                summary="Failed to generate visualization due to an error"
            )
