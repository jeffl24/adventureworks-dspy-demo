import logging
import time
from typing import Any, Optional
from dataclasses import field
from pydantic import BaseModel

from src.app_config.environment import (
    MAX_PLANNING_TURNS,
)
from src.app_config.environment import AGENT_CONFIG_PATH
from .agent_registry import AgentRegistry, load_planner_config
from .agent_selector import AgentSelector, AgentSelectorSignature
from src.agents.agent_base.agent import AgentPrediction, DSPyAgentBase
from src.db.user_session.model import PlanningSession, PlanningStep

logger = logging.getLogger(__name__)


class PlannerContext(BaseModel):
    """Lightweight context for planner decisions"""

    original_question: str
    current_question: str
    current_answer: str = ""
    chat_history: str = ""
    step_results: list[dict[str, Any]] = field(default_factory=list)
    query_history: list[dict[str, Any]] = field(default_factory=list)
    retrieved_facts: str = ""
    max_steps: int = MAX_PLANNING_TURNS
    current_step: int = 0
    status: str = "active"  # 'active', 'completed', 'error', or 'needs_clarification'
    session_id: str = ""
    request_config: dict[str, Any] = field(default_factory=dict)


class Planner(DSPyAgentBase):
    """
    Acts as a planner for the user's query and orchestrates the sub-agents.
    Makes decisions about which agent to call next in a multi-step workflow.
    """

    @classmethod
    def get_description(cls) -> str:
        """Get a description of what this agent does"""
        return "Planning my next steps..."

    def __init__(
        self,
        session_id: str = "",
        chat_history: str = "",
        background_tasks=None,
        request_config: Optional[dict[str, Any]] = None,
    ):
        super().__init__()  # Initialize DSPyAgentBase to get TokenTrackingCallback

        # Store context parameters
        self.session_id = session_id
        self.chat_history = chat_history
        self.background_tasks = background_tasks
        self.request_config = request_config or {}

        # Load configuration and set max_steps from config if not provided
        try:
            planner_config = load_planner_config(AGENT_CONFIG_PATH)
            self.max_steps = planner_config.get("stepsLimit", MAX_PLANNING_TURNS)
        except Exception as e:
            logger.warning(f"Failed to load planner config, using defaults: {e}")
            self.max_steps = MAX_PLANNING_TURNS

        self.agent_registry = AgentRegistry(config_path=AGENT_CONFIG_PATH)

        # Use our custom AgentSelector module with the actions available from the agent registry
        self.decision_maker = AgentSelector(
            AgentSelectorSignature, self.agent_registry.get_available_actions()
        )

        logger.info(
            f"Planner initialized with {self.agent_registry.get_agent_count()} agents and max_steps={self.max_steps}"
        )

    @property
    def result_accessor(self) -> str:
        """Name of the results output field on the final DSPy Prediction object."""
        return "agent_answer"

    async def aforward(
        self, question: str, chat_history: Optional[str] = None
    ) -> AgentPrediction:
        """
        DSPy-compatible forward method that emits progress events via emit_status

        Args:
            question: The user's question
            chat_history: The chat history of the user and the agent

        Returns:
            AgentPrediction with the final planning result
        """
        # Log method entry with parameters
        self._log_method_entry(
            "aforward",
            question=question,
            chat_history_length=len(chat_history) if chat_history else 0,
            session_id=self.session_id,
            max_steps=self.max_steps
        )

        start_time = time.time()
        logger.info(f"Processing query: {question[:100]}...")
        logger.debug(f"Chat history length: {len(chat_history) if chat_history else 0} chars")

        # Use stored context from constructor, with parameter as override
        session_id = self.session_id
        # Use parameter chat_history if provided, otherwise fall back to stored self.chat_history
        effective_chat_history = chat_history if chat_history is not None else self.chat_history
        context = {"chat_history": effective_chat_history} if effective_chat_history else None

        # Emit planning start event
        planning_info = {"original_query": question, "max_turns": self.max_steps}
        self.emit_status(
            {
                "answer": "🤔 Starting multi-turn planning...",
                "session_id": session_id,
                "type": "planning_start",
                "planning_info": planning_info,
            }
        )

        # Handle query reformulation if there's chat history
        reformulated_question = await self._reformulate_query_if_needed(
            question, context
        )

        # Initialize context - always create a fresh context for each query
        planner_context = PlannerContext(
            original_question=question,
            current_question=reformulated_question,
            chat_history=context.get("chat_history", "") if context else "",
            session_id=session_id,
            request_config=self.request_config,
        )

        # Initialize session management
        planning_steps: list[PlanningStep] = []
        planning_start_time = int(time.time() * 1000)  # milliseconds timestamp

        # Initialize planning session metadata
        planning_session = PlanningSession(
            session_id=session_id,
            original_query=question,
            current_query=reformulated_question,
            max_turns=self.max_steps,
            steps=[],
            status="active",
            start_time=planning_start_time,
        )

        # Emit planning start event (duplicated to update the current_query)
        # TODO: maybe refactor some of these into a unified "planning_status"?
        planning_info = {
            "original_query": question,
            "current_query": reformulated_question,
            "max_turns": self.max_steps,
        }
        self.emit_status(
            {
                "answer": "Providing reformulated query...",
                "session_id": session_id,
                "type": "planning_start",
                "planning_info": planning_info,
            }
        )

        try:
            # Multi-step processing loop
            while planner_context.current_step < self.max_steps:
                step_start = time.time()
                planner_context.current_step += 1

                logger.info(f"═══ Planning Step {planner_context.current_step}/{self.max_steps} ═══")
                logger.debug(f"  Current answer length: {len(planner_context.current_answer)} chars")
                logger.debug(f"  Retrieved facts: {len(planner_context.retrieved_facts)} chars")
                logger.debug(f"  Previous steps: {len(planner_context.step_results)}")

                # Make decision about next action using AgentSelector
                logger.debug("Calling AgentSelector to determine next action")
                decision = await self.decision_maker.acall(planner_context)

                # Update current answer with planner's decision
                planner_context.current_answer = getattr(
                    decision, "updated_answer", planner_context.current_answer
                )

                # Check if planner decided to stop, but ensure at least one action is executed
                should_stop = getattr(decision, "should_stop", False)
                next_action = getattr(decision, "next_action", "")
                reasoning = getattr(decision, "reasoning", "")

                logger.debug(f"  Decision: should_stop={should_stop}, next_action={next_action}")
                if reasoning:
                    logger.debug(f"  Reasoning: {reasoning[:200]}...")

                if should_stop:
                    # Don't allow stopping on the first step - we need at least one agent action
                    if planner_context.current_step == 1:
                        logger.info(
                            "Planner wanted to stop on step 1, but forcing at least one action to be executed"
                        )
                        # Force execution with a default action if none provided
                        should_stop = False
                        if not next_action:
                            next_action = "clarification"
                            logger.info(
                                "No next_action provided, defaulting to clarification"
                            )
                    else:
                        logger.info(
                            f"Planner decided to stop after step {planner_context.current_step}"
                        )
                        break

                if not next_action:
                    # No next action but should_stop was False - this shouldn't happen
                    logger.warning(
                        f"No next action specified but should_stop was False at step {planner_context.current_step}"
                    )
                    break
                # If we have a next action, execute it
                step = PlanningStep(
                    id=f"{next_action}-{planner_context.current_step}-{int(time.time() * 1000)}",
                    agent_name=next_action,
                    agent_description=self._get_agent_description(next_action),
                    selection_reasoning=getattr(decision, "reasoning", ""),
                    status="in_progress",
                    step_number=planner_context.current_step,
                    timestamp=int(time.time() * 1000),
                )
                planning_steps.append(step)

                # Emit agent selection event
                self.emit_status(
                    {
                        "type": "agent_selected",
                        "agent_name": next_action,
                        "agent_description": self._get_agent_description(next_action),
                        "selection_reasoning": getattr(decision, "reasoning", ""),
                        "step_number": planner_context.current_step,
                        "session_id": session_id,
                    }
                )

                # Execute the decided action
                logger.info(f"Executing action: {next_action}")
                agent_response = await self._execute_action(
                    next_action, planner_context
                )

                # Update the corresponding step
                step.status = "completed" if agent_response.success else "error"
                step.results_summary = agent_response.summary
                step.detailed_results = agent_response.get_detailed_results()
                step.agent_answer = agent_response.agent_answer
                step.error = agent_response.error

                # Log step completion
                step_duration = time.time() - step_start
                logger.info(f"  Step {planner_context.current_step} completed in {step_duration:.2f}s")
                logger.debug(f"  Success: {agent_response.success}")
                logger.debug(f"  Summary: {agent_response.summary[:100]}...")
                if agent_response.error:
                    logger.warning(f"  Error: {agent_response.error}")

                # Emit agent completion event
                self.emit_status(
                    {
                        "type": "agent_completed",
                        "agent_name": next_action,
                        "success": agent_response.success,
                        "results_summary": agent_response.summary,
                        "detailed_results": agent_response.get_detailed_results(),
                        "agent_answer": agent_response.agent_answer,
                        "step_number": planner_context.current_step,
                        "session_id": session_id,
                        "error": agent_response.error,
                    }
                )

                # Update context with results
                planner_context.step_results.append(
                    {
                        "step": planner_context.current_step,
                        "action": next_action,
                        "agent_response": agent_response,
                    }
                )

                # Handle fact retrieval results
                if next_action == "fact" and agent_response.success:
                    retrieved_facts = agent_response.get_detailed_results().get(
                        "retrieved_facts", ""
                    )
                    if retrieved_facts:
                        planner_context.retrieved_facts = retrieved_facts
                        logger.info(
                            f"Updated context with {len(retrieved_facts.split('\\n'))} retrieved facts"
                        )

                # Check if user input is needed
                if agent_response.get_detailed_results().get("needs_user_input", False):
                    # Get the message to the user from agent_answer or fallback
                    message_to_user = (
                        agent_response.agent_answer
                        or "I need some clarification before I can continue."
                    )

                    clarification_duration = time.time() - start_time
                    logger.info(f"═══ Planning paused for clarification ═══")
                    logger.info(f"  Steps completed: {planner_context.current_step}")
                    logger.info(f"  Duration: {clarification_duration:.2f}s")
                    logger.debug(f"  Clarification message: {message_to_user[:150]}...")

                    # Update the planning context status
                    planner_context.status = "needs_clarification"
                    planning_session.status = "needs_clarification"
                    planning_session.end_time = int(time.time() * 1000)
                    planning_session.steps = planning_steps

                    # Emit clarification questions as planning completion
                    self.emit_status(
                        {
                            "session_id": session_id,
                            "type": "planning_complete",
                            "planning_complete": True,
                            "planning_session": planning_session.model_dump(),
                        }
                    )

                    # End planning. We'll restart with the next user message and pick up their
                    # clarification with query reformulation.
                    clarification_result = AgentPrediction(
                        success=True,
                        agent_answer=message_to_user,
                        summary="Planning completed - needs user clarification",
                        planning_session=planning_session.model_dump(),
                    )

                    self._log_method_exit("aforward", result=clarification_result, duration=clarification_duration)
                    return clarification_result

                # Check for errors
                if agent_response.error:
                    logger.error(
                        f"Error in step {planner_context.current_step}: {agent_response.error}"
                    )
                    break

            # Log completion information
            logger.info(f"Query processing completed for session {session_id}")
            logger.info(f"Processing completed in {planner_context.current_step} steps")

            # Finalize planning session
            planning_session.status = "completed"
            planning_session.end_time = int(time.time() * 1000)
            planning_session.steps = planning_steps

            # Trigger background fact learning if we performed any steps
            logger.info(
                f"Background tasks check: background_tasks={self.background_tasks is not None}, current_step={planner_context.current_step}"
            )

            if self.background_tasks and planner_context.current_step > 0:
                from ..background_tasks import trigger_fact_learning_with_retry

                self.background_tasks.add_task(
                    trigger_fact_learning_with_retry,
                    session_id,
                    question,
                    planner_context.step_results,
                )
                logger.info(f"Queued background fact learning for session {session_id}")
            else:
                if not self.background_tasks:
                    logger.warning(
                        f"Background tasks not available for session {session_id} - background_tasks is None"
                    )
                if planner_context.current_step <= 0:
                    logger.warning(
                        f"No steps executed for session {session_id} - current_step={planner_context.current_step}"
                    )

            # Emit planning completion status
            final_answer = (
                planner_context.current_answer or "Unable to provide a complete answer"
            )
            self.emit_status(
                {
                    "session_id": session_id,
                    "type": "planning_complete",
                    "planning_complete": True,
                    "planning_session": planning_session.model_dump(),
                }
            )

            # Log completion with total duration
            total_duration = time.time() - start_time
            logger.info(f"═══ Planning completed successfully ═══")
            logger.info(f"  Total steps: {planner_context.current_step}")
            logger.info(f"  Total duration: {total_duration:.2f}s")
            logger.info(f"  Average per step: {total_duration/planner_context.current_step:.2f}s")
            logger.debug(f"  Final answer length: {len(final_answer)} chars")

            # Return successful completion
            final_result = AgentPrediction(
                success=True,
                agent_answer=final_answer,
                summary=f"Planning completed successfully in {planner_context.current_step} steps",
                planning_session=planning_session.model_dump(),
            )

            self._log_method_exit("aforward", result=final_result, duration=total_duration)
            return final_result

        except Exception as e:
            total_duration = time.time() - start_time
            logger.error(f"Error in planner: {e}", exc_info=True)

            # Log error information
            logger.error(f"═══ Planning failed ═══")
            logger.error(f"  Steps completed: {planner_context.current_step}")
            logger.error(f"  Duration before error: {total_duration:.2f}s")
            logger.error(f"  Error type: {type(e).__name__}")

            # Finalize planning session with error
            planning_session.status = "error"
            planning_session.end_time = int(time.time() * 1000)
            planning_session.steps = planning_steps

            error_message = "An error occurred. Please try again in a new chat."
            self.emit_status(
                {
                    "answer": error_message,
                    "session_id": session_id,
                    "type": "planning_complete",
                    "planning_complete": True,
                    "planning_session": planning_session.model_dump(),
                }
            )

            # Return error result
            error_result = AgentPrediction(
                success=False,
                agent_answer=error_message,
                error=str(e),
                summary=f"Planning failed after {planner_context.current_step} steps",
                planning_session=planning_session.model_dump(),
            )

            self._log_error("aforward", e)
            return error_result

    async def _execute_action(
        self,
        action: str,
        context: PlannerContext,
    ) -> AgentPrediction:
        """Execute the decided action using the appropriate sub-agent"""

        logger.info(f"Planner._execute_action(action='{action}')")
        logger.debug(f"  Context: step={context.current_step}, session={context.session_id}")

        try:
            # Get agent from registry
            agent = self.agent_registry.get_agent(action)
            if agent:
                logger.info(f"  Calling {agent.__class__.__name__}.acall()")
                logger.debug(f"  Agent module: {agent.__class__.__module__}")

                result = await agent.acall(context)

                logger.info(f"  {agent.__class__.__name__} completed")
                logger.debug(f"  Success: {result.success}, Error: {result.error}")

                return result
            else:
                logger.error(f"  Unknown action: {action}")
                logger.error(f"  Available actions: {self.agent_registry.get_available_actions()}")
                return AgentPrediction(
                    success=False,
                    error=f"Unknown action: {action}",
                    summary=f"Unknown action: {action}",
                    should_stop=True,
                )

        except Exception as e:
            logger.error(f"Error executing action {action}: {e}", exc_info=True)
            return AgentPrediction(
                success=False,
                error=str(e),
                summary=f"Error encountered in {action}",
                should_stop=True,
            )

    def _get_agent_description(self, agent_name: str) -> str:
        """Get description for the specified agent"""
        return self.agent_registry.get_description(agent_name)

    def _format_reasoning(self, context: PlannerContext) -> str:
        """Format the reasoning trail for the final response"""
        reasoning_parts = []
        for step_result in context.step_results:
            step_num = step_result["step"]
            action = step_result["action"]
            summary = step_result["agent_response"].summary
            reasoning_parts.append(f"Step {step_num}: {action} - {summary}")

        return "; ".join(reasoning_parts)

    async def _reformulate_query_if_needed(
        self, question: str, context: Optional[dict[str, Any]] = None
    ) -> str:
        """Reformulate query based on chat history if available"""
        if not context or not context.get("chat_history"):
            logger.info(f"No reformulation required for input: {question}")
            return question

        try:
            # Get chat history from context
            chat_history = context.get("chat_history", "")
            if isinstance(chat_history, str) and chat_history.strip():
                # Convert string to list format expected by reformulation agent
                chat_history_list = [
                    msg.strip() for msg in chat_history.split("\n") if msg.strip()
                ]

                if chat_history_list:
                    # Use the QueryReformulationAgent from sub_agents
                    from .sub_agents import QueryReformulationAgent

                    reformulation_agent = QueryReformulationAgent()

                    reformulated_query = await reformulation_agent.reformulate_query(
                        input_query=question, chat_history=chat_history_list
                    )

                    if reformulated_query and reformulated_query != question:
                        logger.info(
                            f"Query reformulated from '{question}' to '{reformulated_query}'"
                        )
                        return reformulated_query

            logger.info(f"No reformulation needed for input: {question}")
            return question

        except Exception as e:
            logger.error(f"Error in query reformulation: {e}")
            return question  # Return original on error
