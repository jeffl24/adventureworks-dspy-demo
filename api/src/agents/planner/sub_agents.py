import asyncio
import logging
from typing import Optional
import dspy
from src.db.db import AsyncSessionLocal

from src.app_config.environment import (
    ENABLE_DSPY_CACHE,
    QUERY_HANDLING_LLM_MODEL_ID,
    QUERY_HANDLING_MAX_TOKEN_COUNT,
    QUERY_HANDLING_MODEL_TEMPERATURE,
    ENABLE_FACT_SYSTEM,
)

if ENABLE_FACT_SYSTEM:
    from src.services.embedding_service import get_embedding_service
    from src.db.models import FactLearningQueue

from src.agents.agent_base.agent import DSPyAgentBase, AgentPrediction
from src.agents.agent_base.logging_utils import log_agent_method

logger = logging.getLogger(__name__)


class ClarificationSignature(dspy.Signature):
    """Generate 1 or 2 clarifying questions for ambiguous user questions.
    If a user mentioned a time span without a timezone, clarify which timezone they meant.
    Be concise. Don't pepper the user with questions, just ask for what you need.

    IMPORTANT: This system CAN generate charts, graphs, and visualizations using the charting agent.
    Do NOT tell users that charts/plots are unavailable - they ARE available through the charting agent.
    If the user asks for a chart, do NOT generate a clarification - let the charting agent handle it.
    """

    current_question: str = dspy.InputField(desc="The question that the user asked")

    reasoning: str = dspy.OutputField(desc="Reasoning for the clarification decision")
    needs_clarification: bool = dspy.OutputField(
        desc="Whether the question needs user clarification"
    )
    message_to_user: str = dspy.OutputField(
        desc="A complete, formatted message to the user with all clarifying questions. Format multiple questions as a list if needed."
    )


class QueryReformulationSignature(dspy.Signature):
    """Reformulate a user's question based on chat history to make it more specific and searchable."""

    chat_history: list[str] = dspy.InputField(desc="Previous conversation messages")
    input: str = dspy.InputField(desc="Current user question")
    reformulated_query: str = dspy.OutputField(
        desc="A reformulated query that incorporates context from chat history"
    )


class FactLookupSignature(dspy.Signature):
    """Look up relevant facts for the question"""

    question: str = dspy.InputField(desc="The question to find facts for")

    relevant_facts: str = dspy.OutputField(desc="Relevant facts found")
    fact_sources: str = dspy.OutputField(desc="Sources of the facts")
    confidence: str = dspy.OutputField(desc="Confidence level in the facts")


class FactLearnerSignature(dspy.Signature):
    """Identify and queue new facts for expert review.
    Extract atomic (self-contained and irreducible) facts that could be useful for future queries about the system.
    Focus on system behavior facts that you would expect to generalize across time, and facts that are helpful for analysis. Facts related to specific events should be avoided.
    """

    question: str = dspy.InputField(desc="The question being processed")
    previous_results: str = dspy.InputField(desc="Everything that we found so far")

    reasoning: str = dspy.OutputField(
        desc="Think through whether we have potential new facts worth learning"
    )
    new_facts_detected: bool = dspy.OutputField(desc="Whether new facts were detected")
    facts_list: str = dspy.OutputField(
        desc="New facts, separated by newlines. Example: 'A fact about the system\na separate unrelated fact about the system'"
    )


class ClarificationAgent(DSPyAgentBase):
    """Agent for handling question clarification and reformulation"""

    @classmethod
    def get_description(cls) -> str:
        """Get a description of what this agent does"""
        return "Considering asking for clarification..."

    def __init__(self):
        super().__init__()
        self._lm = dspy.LM(
            model=QUERY_HANDLING_LLM_MODEL_ID,
            max_tokens=QUERY_HANDLING_MAX_TOKEN_COUNT,
            temperature=QUERY_HANDLING_MODEL_TEMPERATURE,
            cache=ENABLE_DSPY_CACHE,
            cache_in_memory=ENABLE_DSPY_CACHE,
        )
        self.predictor = dspy.ChainOfThought(ClarificationSignature)

    @property
    def lm(self):
        """Get the language model for this agent"""
        return self._lm

    @log_agent_method
    async def aforward(self, context) -> AgentPrediction:
        """Execute clarification logic"""
        self.logger.debug(f"Current question: {context.current_question[:100]}")
        self.logger.debug(f"Session ID: {getattr(context, 'session_id', 'N/A')}")

        try:
            self.logger.debug("Calling ChainOfThought predictor for clarification decision")
            with dspy.context(lm=self.lm, track_usage=True, callbacks=self.callbacks):
                result = await self.predictor.acall(
                    current_question=context.current_question
                )

            self.logger.debug(f"Predictor result - needs_clarification: {result.needs_clarification}")

            if result.needs_clarification:
                self.logger.info(f"Clarification needed")
                self.logger.debug(f"Message to user: {result.message_to_user[:150]}...")
                return AgentPrediction(
                    result,
                    agent_answer=result.message_to_user,
                    reasoning=result.reasoning,
                    summary="Generated clarifying questions for user",
                    needs_user_input=True,
                )
            else:
                self.logger.info("No clarification needed")
                return AgentPrediction(
                    result,
                    agent_answer=result.message_to_user,
                    reasoning=result.reasoning,
                    summary="No clarification needed",
                )

        except Exception as e:
            self.logger.error(f"Error in clarification agent: {e}", exc_info=True)
            return AgentPrediction(
                success=False,
                error=str(e),
                summary=f"Clarification error: {str(e)}",
            )


class FactAgent(DSPyAgentBase):
    """Agent for looking up relevant facts using semantic search"""

    @classmethod
    def get_description(cls) -> str:
        """Get a description of what this agent does"""
        return "Looking up relevant facts..."

    def __init__(self):
        super().__init__()
        self._lm = dspy.LM(
            model=QUERY_HANDLING_LLM_MODEL_ID,
            max_tokens=QUERY_HANDLING_MAX_TOKEN_COUNT,
            temperature=QUERY_HANDLING_MODEL_TEMPERATURE,
            cache=ENABLE_DSPY_CACHE,
            cache_in_memory=ENABLE_DSPY_CACHE,
        )
        self.predictor = dspy.ChainOfThought(FactLookupSignature)

    @property
    def lm(self):
        """Get the language model for this agent"""
        return self._lm

    @log_agent_method
    async def aforward(self, context) -> AgentPrediction:
        """Execute fact lookup using semantic search"""
        self.logger.debug(f"Query text: {context.current_question[:100]}")

        # Check if fact system is enabled
        if not ENABLE_FACT_SYSTEM:
            self.logger.info("Fact system disabled, skipping fact lookup")
            return AgentPrediction(
                success=True,
                agent_answer="",
                summary="Fact system disabled",
            )

        try:
            self.logger.debug("Getting embedding service")
            embedding_service = get_embedding_service()

            # Get database session using the sessionmaker
            async with AsyncSessionLocal() as session:
                self.logger.debug("Searching for similar facts (limit=25, threshold=0.7)")
                # Find similar facts using semantic search
                similar_facts = await embedding_service.find_similar_facts(
                    session=session,
                    query_text=context.current_question,
                    limit=25,
                    threshold=0.7,
                )

                if similar_facts:
                    self.logger.info(f"Found {len(similar_facts)} relevant facts")

                    # Log similarity scores for debugging
                    if similar_facts:
                        top_scores = [f"{similarity:.3f}" for _, similarity in similar_facts[:3]]
                        self.logger.debug(f"Top similarity scores: {', '.join(top_scores)}")

                    # Format facts as simple list
                    facts_text = []
                    for fact, similarity in similar_facts:
                        facts_text.append(f"- {fact.fact_text}")
                        self.logger.debug(f"  Fact (similarity={similarity:.3f}): {fact.fact_text[:80]}...")

                    formatted_facts = "\n".join(facts_text)

                    return AgentPrediction(
                        success=True,
                        agent_answer=formatted_facts,
                        summary=f"Retrieved {len(similar_facts)} relevant facts",
                        facts_found=len(similar_facts),
                        retrieved_facts=formatted_facts,  # Return facts for planner to handle
                    )
                else:
                    self.logger.info("No relevant facts found")
                    return AgentPrediction(
                        success=True,
                        agent_answer="",
                        summary="No relevant facts found",
                        facts_found=0,
                    )

        except Exception as e:
            self.logger.error(f"Error in fact agent: {e}", exc_info=True)
            return AgentPrediction(
                success=False,
                error=str(e),
                summary=f"Fact lookup error: {str(e)}",
            )


class FactLearnerAgent(DSPyAgentBase):
    """Agent for identifying and queuing new facts for expert review"""

    @classmethod
    def get_description(cls) -> str:
        """Get a description of what this agent does"""
        return "I think I noticed a pattern. Determining if we should remember it..."

    def __init__(self):
        super().__init__()
        self._lm = dspy.LM(
            model=QUERY_HANDLING_LLM_MODEL_ID,
            max_tokens=QUERY_HANDLING_MAX_TOKEN_COUNT,
            temperature=QUERY_HANDLING_MODEL_TEMPERATURE,
            cache=ENABLE_DSPY_CACHE,
            cache_in_memory=ENABLE_DSPY_CACHE,
        )
        self.predictor = dspy.ChainOfThought(FactLearnerSignature)

    @property
    def lm(self):
        """Get the language model for this agent"""
        return self._lm

    @log_agent_method
    async def aforward(self, context) -> AgentPrediction:
        """Execute fact learning with duplicate detection and queue management"""
        self.logger.debug(f"Question: {context.current_question[:100]}")
        self.logger.debug(f"Step results count: {len(getattr(context, 'step_results', []))}")

        # Check if fact system is enabled
        if not ENABLE_FACT_SYSTEM:
            self.logger.info("Fact system disabled, skipping fact learning")
            return AgentPrediction(
                success=True,
                new_facts_detected=False,
                summary="Fact system disabled",
            )

        try:
            # First, use LLM to detect if there are potential new facts
            self.logger.debug("Calling ChainOfThought predictor to detect new facts")
            with dspy.context(lm=self.lm, track_usage=True, callbacks=self.callbacks):
                result = await self.predictor.acall(
                    question=context.current_question,
                    previous_results=context.step_results,
                )

            self.logger.debug(f"Predictor result - new_facts_detected: {result.new_facts_detected}")

            if result.new_facts_detected:
                self.logger.info("New facts detected by LLM")

                # Parse the facts list (newline-separated)
                facts_text = result.facts_list.strip()
                if not facts_text:
                    self.logger.warning("Empty facts list detected")
                    return AgentPrediction(
                        result,
                        new_facts_detected=False,
                        summary="Empty facts list detected",
                    )

                # Split facts by newlines and clean them
                fact_lines = [
                    line.strip() for line in facts_text.split("\n") if line.strip()
                ]

                if not fact_lines:
                    self.logger.warning("No valid facts found after parsing")
                    return AgentPrediction(
                        result, new_facts_detected=False, summary="No valid facts found"
                    )

                self.logger.info(f"Parsed {len(fact_lines)} fact(s) from LLM response")

                self.logger.debug("Getting embedding service for duplicate detection")
                embedding_service = get_embedding_service()
                processed_facts = []
                duplicates_found = []

                async with AsyncSessionLocal() as session:
                    for idx, fact_text in enumerate(fact_lines, 1):
                        self.logger.debug(f"Processing fact {idx}/{len(fact_lines)}: {fact_text[:60]}...")

                        # Check for duplicates in both existing facts and learning queue
                        self.logger.debug(f"  Checking for similar existing facts (threshold=0.9)")
                        similar_facts = await embedding_service.find_similar_facts(
                            session=session,
                            query_text=fact_text,
                            limit=3,
                            threshold=0.9,  # Higher threshold for duplicate detection
                        )

                        self.logger.debug(f"  Checking for similar queued facts (threshold=0.9)")
                        similar_queue_items = (
                            await embedding_service.find_similar_queue_items(
                                session=session,
                                query_text=fact_text,
                                limit=3,
                                threshold=0.9,
                            )
                        )

                        if similar_facts or similar_queue_items:
                            # Found potential duplicates
                            duplicate_info = {
                                "fact_text": (
                                    fact_text[:100] + "..."
                                    if len(fact_text) > 100
                                    else fact_text
                                ),
                                "similar_existing": len(similar_facts),
                                "similar_queued": len(similar_queue_items),
                            }
                            duplicates_found.append(duplicate_info)
                            self.logger.info(
                                f"  ⊘ Potential duplicate: {len(similar_facts)} existing, {len(similar_queue_items)} queued"
                            )
                            continue

                        # No duplicates found, add to learning queue with embedding
                        self.logger.debug(f"  Creating new queue item")
                        new_queue_item = await embedding_service.create_queue_item(
                            fact_text=fact_text,
                            source_session_id=getattr(context, "session_id", None),
                            source_context=f"Question: {context.current_question}\nResults: {str(context.step_results)[:500]}...",
                            status="pending",
                        )

                        session.add(new_queue_item)
                        await session.commit()
                        await session.refresh(new_queue_item)
                        processed_facts.append(
                            fact_text[:100] + "..."
                            if len(fact_text) > 100
                            else fact_text
                        )
                        self.logger.info(f"  ✓ Added fact to learning queue")

                # Create summary of results
                summary_parts = []
                if processed_facts:
                    summary_parts.append(
                        f"Added {len(processed_facts)} new facts to learning queue"
                    )
                if duplicates_found:
                    summary_parts.append(
                        f"Skipped {len(duplicates_found)} potential duplicates"
                    )

                if processed_facts:
                    self.logger.info(f"Successfully added {len(processed_facts)} facts to learning queue")
                    return AgentPrediction(
                        result,
                        reasoning=result.reasoning,
                        new_facts_detected=True,
                        facts_processed=len(processed_facts),
                        duplicates_skipped=len(duplicates_found),
                        facts_list=result.facts_list,
                        summary=(
                            " and ".join(summary_parts)
                            if summary_parts
                            else "Processed facts for learning queue"
                        ),
                    )
                else:
                    return AgentPrediction(
                        result,
                        new_facts_detected=False,
                        duplicates_skipped=len(duplicates_found),
                        summary=(
                            f"All {len(duplicates_found)} detected facts were potential duplicates"
                            if duplicates_found
                            else "No valid facts to process"
                        ),
                    )

            else:
                self.logger.info("No new facts detected by LLM")
                return AgentPrediction(
                    result, new_facts_detected=False, summary="No new facts detected"
                )

        except Exception as e:
            self.logger.error(f"Error in fact learner agent: {e}", exc_info=True)
            return AgentPrediction(
                success=False,
                error=str(e),
                summary=f"Fact learner error: {str(e)}",
            )


class QueryReformulationAgent(dspy.Module):
    """Agent for reformulating queries based on chat history"""

    @classmethod
    def get_description(cls) -> str:
        """Get a description of what this agent does"""
        return "Rewording the user's message a bit..."

    def __init__(self):
        self.lm = dspy.LM(
            model=QUERY_HANDLING_LLM_MODEL_ID,
            max_tokens=QUERY_HANDLING_MAX_TOKEN_COUNT,
            temperature=QUERY_HANDLING_MODEL_TEMPERATURE,
            cache=ENABLE_DSPY_CACHE,
            cache_in_memory=ENABLE_DSPY_CACHE,
        )
        self.predictor = dspy.ChainOfThought(QueryReformulationSignature)

    async def reformulate_query(self, input_query: str, chat_history: list[str]) -> str:
        """Reformulate a query based on chat history"""
        agent_logger = logging.getLogger(f"{self.__class__.__module__}.{self.__class__.__name__}")
        agent_logger.info("Reformulating query with chat history context")
        agent_logger.debug(f"Input query: {input_query[:100]}")
        agent_logger.debug(f"Chat history items: {len(chat_history)}")

        try:
            result = await self.aforward(input_query, chat_history)

            reformulated = result.reformulated_query
            if reformulated and reformulated.strip() != input_query.strip():
                agent_logger.info(
                    f"Query reformulated: '{input_query[:50]}...' → '{reformulated[:50]}...'"
                )
                agent_logger.debug(f"  Original: {input_query}")
                agent_logger.debug(f"  Reformulated: {reformulated}")
                return reformulated
            else:
                agent_logger.info("No reformulation needed")
                return input_query

        except Exception as e:
            agent_logger.error(f"Error in query reformulation: {e}", exc_info=True)
            return input_query  # Return original on error

    async def aforward(
        self, input_query: str, chat_history: list[str]
    ) -> dspy.Prediction:
        with dspy.context(lm=self.lm):
            result = await self.predictor.acall(
                input=input_query, chat_history=chat_history
            )

        return result

    def forward(
        self, question: str, chat_history: Optional[str] = None
    ) -> AgentPrediction:
        """
        Synchronous wrapper of aforward used for evaluation and optimization
        """
        return asyncio.run(self.acall(question, chat_history))
