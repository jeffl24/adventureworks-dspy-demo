"""
Knowledge Agent for RAG-based Document Retrieval

This agent retrieves relevant documents from the knowledge base and
generates answers with inline citations [1], [2], etc.

The agent:
1. Receives a question from the Planner
2. Searches the knowledge base for relevant chunks
3. Formats chunks with citation markers
4. Uses LLM to generate an answer with citations
5. Returns the answer with source references for the frontend
"""

import logging
from typing import Optional

import dspy

from ...app_config.environment import (
    ENABLE_KNOWLEDGE_SYSTEM,
    ENABLE_DSPY_CACHE,
    QUERY_HANDLING_LLM_MODEL_ID,
    QUERY_HANDLING_MAX_TOKEN_COUNT,
    QUERY_HANDLING_MODEL_TEMPERATURE,
    KNOWLEDGE_MAX_RESULTS,
    KNOWLEDGE_SIMILARITY_THRESHOLD,
)
from ...db.db import AsyncSessionLocal
from ...services.knowledge_embedding_service import get_knowledge_embedding_service
from ...services.citation_formatter import CitationFormatter, FormattedContext
from ..agent_base.agent import DSPyAgentBase, AgentPrediction
from ..agent_base.logging_utils import log_agent_method

logger = logging.getLogger(__name__)


class KnowledgeRAGSignature(dspy.Signature):
    """
    Answer questions using retrieved knowledge documents with inline citations.

    Instructions:
    - Use ONLY the information from the provided documents to answer
    - Include inline citations like [1], [2] when referencing information
    - If the documents don't contain relevant information, say so clearly
    - Be concise but thorough in your answer
    - Always cite your sources with the appropriate [N] markers
    """

    question: str = dspy.InputField(
        desc="The user's question to answer"
    )
    retrieved_documents: str = dspy.InputField(
        desc="Relevant document chunks with [N] citation markers"
    )
    source_list: str = dspy.InputField(
        desc="List of sources for each [N] marker"
    )

    reasoning: str = dspy.OutputField(
        desc="Think through which documents are relevant and how they answer the question"
    )
    answer: str = dspy.OutputField(
        desc="Your answer with inline citations like [1], [2]. Include citations for all claims."
    )
    citations_used: str = dspy.OutputField(
        desc="Comma-separated list of citation numbers used (e.g., '1, 2, 3')"
    )


class KnowledgeAgent(DSPyAgentBase):
    """
    RAG agent for answering questions from knowledge base documents.

    This agent:
    1. Performs semantic search over indexed documents
    2. Formats retrieved chunks with citation markers
    3. Uses LLM to generate cited answers
    4. Returns sources for frontend display
    """

    @classmethod
    def get_description(cls) -> str:
        """Description shown during planning."""
        return "Searching knowledge base documentation..."

    def __init__(self):
        super().__init__()
        self._lm = dspy.LM(
            model=QUERY_HANDLING_LLM_MODEL_ID,
            max_tokens=QUERY_HANDLING_MAX_TOKEN_COUNT,
            temperature=QUERY_HANDLING_MODEL_TEMPERATURE,
            cache=ENABLE_DSPY_CACHE,
            cache_in_memory=ENABLE_DSPY_CACHE,
        )
        self.predictor = dspy.ChainOfThought(KnowledgeRAGSignature)
        self.citation_formatter = CitationFormatter()
        self.embedding_service = get_knowledge_embedding_service()

    @property
    def lm(self) -> dspy.LM:
        """Get the language model for this agent."""
        return self._lm

    @property
    def data_map(self) -> dict[str, str]:
        """Map tool names to frontend datum names."""
        return {"knowledge_search": "sources"}

    @log_agent_method
    async def aforward(self, context) -> AgentPrediction:
        """
        Execute knowledge retrieval and answer generation.

        Args:
            context: PlannerContext with current_question and other state

        Returns:
            AgentPrediction with answer, sources, and metadata
        """
        self.logger.info("Starting knowledge retrieval")
        self.logger.debug(f"Question: {context.current_question[:100]}")

        # Check if knowledge system is enabled
        if not ENABLE_KNOWLEDGE_SYSTEM:
            self.logger.info("Knowledge system disabled")
            return AgentPrediction(
                success=True,
                agent_answer="The knowledge base is currently disabled.",
                summary="Knowledge system disabled",
            )

        try:
            # Step 1: Retrieve relevant chunks
            self.logger.debug("Searching for relevant documents")
            formatted_context = await self._retrieve_and_format(
                query=context.current_question,
            )

            if formatted_context.chunk_count == 0:
                self.logger.info("No relevant documents found")
                return AgentPrediction(
                    success=True,
                    agent_answer=(
                        "I couldn't find any relevant information in the knowledge base "
                        "for your question. This might be a topic not covered in the "
                        "available documentation."
                    ),
                    summary="No relevant documents found",
                    chunks_searched=0,
                )

            self.logger.info(f"Found {formatted_context.chunk_count} relevant chunks")

            # Step 2: Generate answer with citations
            self.logger.debug("Generating answer with citations")
            with dspy.context(lm=self.lm, track_usage=True, callbacks=self.callbacks):
                result = await self.predictor.acall(
                    question=context.current_question,
                    retrieved_documents=formatted_context.chunks_text,
                    source_list=formatted_context.source_list,
                )

            # Step 3: Parse citations used
            citations_used = self._parse_citations_used(result.citations_used)
            self.logger.debug(f"Citations used: {citations_used}")

            # Step 4: Format sources for frontend
            sources = self.citation_formatter.citations_to_sources(
                formatted_context.citations
            )

            # Step 5: Build answer with reference list
            answer = result.answer

            # Optionally append reference list
            if formatted_context.citations:
                reference_list = self.citation_formatter.format_reference_list(
                    formatted_context.citations
                )
                answer = f"{answer}\n\n{reference_list}"

            self.logger.info(
                f"Generated answer with {len(citations_used)} citations from "
                f"{formatted_context.chunk_count} documents"
            )

            return AgentPrediction(
                success=True,
                agent_answer=answer,
                reasoning=result.reasoning,
                summary=f"Found {formatted_context.chunk_count} relevant documents",
                sources=sources,
                chunks_searched=formatted_context.chunk_count,
                citations_used=citations_used,
            )

        except Exception as e:
            self.logger.error(f"Error in knowledge agent: {e}", exc_info=True)
            return AgentPrediction(
                success=False,
                error=str(e),
                summary=f"Knowledge retrieval error: {str(e)}",
            )

    async def _retrieve_and_format(
        self,
        query: str,
        limit: int = KNOWLEDGE_MAX_RESULTS,
        threshold: float = KNOWLEDGE_SIMILARITY_THRESHOLD,
    ) -> FormattedContext:
        """
        Retrieve relevant chunks and format for LLM.

        Returns FormattedContext with chunks_text, source_list, and citations.
        """
        async with AsyncSessionLocal() as session:
            # Search for relevant chunks
            chunks_with_docs = await self.embedding_service.find_relevant_chunks(
                session=session,
                query_text=query,
                limit=limit,
                threshold=threshold,
                # Prioritize paragraph and section chunks for detailed answers
                chunk_types=["paragraph", "section"],
            )

            if not chunks_with_docs:
                return FormattedContext(
                    chunks_text="No relevant documents found.",
                    source_list="",
                    citations=[],
                )

            # Format for LLM
            return self.citation_formatter.format_for_llm(chunks_with_docs)

    def _parse_citations_used(self, citations_str: str) -> list[int]:
        """Parse the citations_used output from LLM."""
        if not citations_str:
            return []

        try:
            # Handle various formats: "1, 2, 3" or "1,2,3" or "[1, 2, 3]"
            cleaned = citations_str.strip().strip("[]")
            parts = [p.strip() for p in cleaned.split(",") if p.strip()]
            return [int(p) for p in parts if p.isdigit()]
        except Exception as e:
            self.logger.warning(f"Failed to parse citations: {citations_str}, error: {e}")
            return []
