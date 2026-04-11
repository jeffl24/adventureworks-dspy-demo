"""
Citation Formatter for Knowledge Base RAG

Formats retrieved chunks into citation-ready format for the LLM
and formats the final citation list for the response.

Citation format:
- Inline: [1], [2], [3] in the response text
- Reference list: Numbered list at end with document details
"""

import logging
from dataclasses import dataclass, field
from typing import Optional

from ..db.knowledge_models import KnowledgeChunk, KnowledgeDocument

logger = logging.getLogger(__name__)


@dataclass
class Citation:
    """
    Represents a single citation reference.

    Used both for formatting chunks for the LLM and
    for displaying in the frontend.
    """

    index: int  # Citation number [1], [2], etc.
    document_title: str
    filename: str
    file_type: str
    page_number: Optional[int] = None
    section_title: Optional[str] = None
    chunk_excerpt: str = ""  # First ~150 chars for preview
    similarity: float = 0.0
    chunk_id: int = 0
    document_id: int = 0

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "index": self.index,
            "document_title": self.document_title,
            "filename": self.filename,
            "file_type": self.file_type,
            "page_number": self.page_number,
            "section_title": self.section_title,
            "chunk_excerpt": self.chunk_excerpt,
            "similarity": round(self.similarity, 3),
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
        }


@dataclass
class FormattedContext:
    """
    Context formatted for LLM consumption.

    Contains the retrieved chunks formatted with citation markers
    and metadata for the LLM to use when generating a response.
    """

    chunks_text: str  # Formatted chunks with [N] markers
    source_list: str  # Source info for each chunk
    citations: list[Citation] = field(default_factory=list)

    @property
    def chunk_count(self) -> int:
        return len(self.citations)


class CitationFormatter:
    """
    Formats retrieved chunks for LLM consumption and citation display.

    Usage:
        formatter = CitationFormatter()
        context = formatter.format_for_llm(chunks_with_docs)
        # Pass context.chunks_text and context.source_list to LLM
        # Use context.citations for frontend display
    """

    def __init__(
        self,
        excerpt_length: int = 150,
        max_chunk_display_length: int = 2000,
    ):
        self.excerpt_length = excerpt_length
        self.max_chunk_display_length = max_chunk_display_length

    def format_for_llm(
        self,
        chunks_with_docs: list[tuple[KnowledgeChunk, KnowledgeDocument, float]],
    ) -> FormattedContext:
        """
        Format retrieved chunks for LLM consumption.

        Args:
            chunks_with_docs: List of (chunk, document, similarity) tuples

        Returns:
            FormattedContext with chunks_text, source_list, and citations
        """
        if not chunks_with_docs:
            return FormattedContext(
                chunks_text="No relevant documents found.",
                source_list="",
                citations=[],
            )

        citations = []
        chunk_texts = []
        source_infos = []

        for i, (chunk, document, similarity) in enumerate(chunks_with_docs, start=1):
            # Create citation
            citation = self._create_citation(
                index=i,
                chunk=chunk,
                document=document,
                similarity=similarity,
            )
            citations.append(citation)

            # Format chunk text with citation marker
            chunk_text = self._format_chunk_text(
                index=i,
                chunk=chunk,
                document=document,
            )
            chunk_texts.append(chunk_text)

            # Format source info
            source_info = self._format_source_info(
                index=i,
                citation=citation,
            )
            source_infos.append(source_info)

        chunks_text = "\n\n---\n\n".join(chunk_texts)
        source_list = "\n".join(source_infos)

        logger.debug(f"Formatted {len(citations)} citations for LLM")

        return FormattedContext(
            chunks_text=chunks_text,
            source_list=source_list,
            citations=citations,
        )

    def _create_citation(
        self,
        index: int,
        chunk: KnowledgeChunk,
        document: KnowledgeDocument,
        similarity: float,
    ) -> Citation:
        """Create a Citation object from chunk and document."""
        # Extract metadata
        metadata = chunk.chunk_metadata or {}
        page_number = metadata.get("page_number") or metadata.get("start_page")
        section_title = metadata.get("section_title")

        # Create excerpt (first N chars, ending at word boundary)
        content = chunk.content.strip()
        if len(content) > self.excerpt_length:
            excerpt = content[: self.excerpt_length]
            # Try to end at a word boundary
            last_space = excerpt.rfind(" ")
            if last_space > self.excerpt_length * 0.7:
                excerpt = excerpt[:last_space]
            excerpt = excerpt.strip() + "..."
        else:
            excerpt = content

        return Citation(
            index=index,
            document_title=document.title or document.filename,
            filename=document.filename,
            file_type=document.file_type,
            page_number=page_number,
            section_title=section_title,
            chunk_excerpt=excerpt,
            similarity=similarity,
            chunk_id=chunk.id,
            document_id=document.id,
        )

    def _format_chunk_text(
        self,
        index: int,
        chunk: KnowledgeChunk,
        document: KnowledgeDocument,
    ) -> str:
        """Format a chunk for LLM with citation marker."""
        content = chunk.content.strip()

        # Truncate if too long
        if len(content) > self.max_chunk_display_length:
            content = content[: self.max_chunk_display_length] + "... [truncated]"

        # Build header with metadata
        header_parts = [f"[{index}]"]

        if document.title:
            header_parts.append(f"From: {document.title}")

        metadata = chunk.chunk_metadata or {}
        if metadata.get("section_title"):
            header_parts.append(f"Section: {metadata['section_title']}")
        if metadata.get("page_number") or metadata.get("start_page"):
            page = metadata.get("page_number") or metadata.get("start_page")
            header_parts.append(f"Page: {page}")

        header = " | ".join(header_parts)

        return f"{header}\n{content}"

    def _format_source_info(self, index: int, citation: Citation) -> str:
        """Format source info line for the LLM."""
        parts = [f"[{index}] {citation.document_title}"]

        if citation.section_title:
            parts.append(f"Section: {citation.section_title}")

        if citation.page_number:
            parts.append(f"Page {citation.page_number}")

        parts.append(f"({citation.filename})")

        return " - ".join(parts[:2]) + " " + " - ".join(parts[2:])

    def format_reference_list(self, citations: list[Citation]) -> str:
        """
        Format citations as a numbered reference list for display.

        Returns markdown-formatted reference list.
        """
        if not citations:
            return ""

        lines = ["## References", ""]

        for citation in citations:
            # Format: [1] Document Title - Section (filename)
            ref_parts = [f"**[{citation.index}]** {citation.document_title}"]

            details = []
            if citation.section_title:
                details.append(citation.section_title)
            if citation.page_number:
                details.append(f"Page {citation.page_number}")

            if details:
                ref_parts.append(f"- {', '.join(details)}")

            ref_parts.append(f"*({citation.filename})*")

            lines.append(" ".join(ref_parts))

        return "\n".join(lines)

    def citations_to_sources(self, citations: list[Citation]) -> list[dict]:
        """
        Convert citations to source format expected by frontend.

        Returns list of source dictionaries compatible with existing
        Source interface in the frontend.
        """
        sources = []

        for citation in citations:
            source = {
                "source": citation.document_title,
                "page_number": citation.page_number,
                "keywords": citation.section_title,
                "type": "knowledge",
                "citation": citation.to_dict(),
            }
            sources.append(source)

        return sources


def format_chunks_for_llm(
    chunks_with_docs: list[tuple[KnowledgeChunk, KnowledgeDocument, float]],
) -> FormattedContext:
    """Convenience function to format chunks for LLM."""
    formatter = CitationFormatter()
    return formatter.format_for_llm(chunks_with_docs)
