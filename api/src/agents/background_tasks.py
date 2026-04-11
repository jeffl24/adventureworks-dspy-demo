"""
Background tasks for the agent system.
Handles asynchronous operations like fact learning that should not block user responses.
"""

import asyncio
import logging
from typing import Dict, Any, List

from src.app_config.environment import ENABLE_FACT_SYSTEM

logger = logging.getLogger(__name__)


async def trigger_fact_learning_with_retry(
    session_id: str,
    question: str,
    step_results: List[Dict[str, Any]],
    max_retries: int = 3,
):
    """Trigger fact learning with exponential backoff retry logic"""
    if not ENABLE_FACT_SYSTEM:
        logger.info("Fact system disabled, skipping background fact learning")
        return

    logger.info(f"Starting background fact learning for session {session_id}")

    for attempt in range(max_retries):
        try:
            await trigger_fact_learning(session_id, question, step_results)
            logger.info(
                f"Background fact learning completed successfully for session {session_id}"
            )
            return
        except Exception as e:
            wait_time = 2**attempt  # Exponential backoff: 1s, 2s, 4s
            logger.warning(f"Fact learning attempt {attempt + 1} failed: {e}")
            if attempt < max_retries - 1:
                logger.info(f"Retrying in {wait_time} seconds...")
                await asyncio.sleep(wait_time)
            else:
                logger.error(
                    f"Fact learning failed after {max_retries} attempts for session {session_id}: {e}"
                )


async def trigger_fact_learning(
    session_id: str, question: str, step_results: List[Dict[str, Any]]
):
    """Execute fact learning as background task"""
    from .planner.sub_agents import FactLearnerAgent
    from .planner.planner import PlannerContext

    # Create context for fact learning
    context = PlannerContext(
        original_question=question,
        current_question=question,
        step_results=step_results,
        session_id=session_id,
    )

    # Run fact learner
    fact_learner = FactLearnerAgent()
    result = await fact_learner.aforward(context)

    logger.info(
        f"Background fact learning completed for session {session_id}: {result.summary}"
    )

    # Log additional details if facts were processed
    if hasattr(result, "facts_processed") and result.facts_processed:
        logger.info(
            f"Added {result.facts_processed} new facts to learning queue from session {session_id}"
        )

    if hasattr(result, "duplicates_skipped") and result.duplicates_skipped:
        logger.info(
            f"Skipped {result.duplicates_skipped} duplicate facts from session {session_id}"
        )
