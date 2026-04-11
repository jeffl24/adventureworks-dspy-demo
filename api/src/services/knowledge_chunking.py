"""
Hierarchical Chunking Service for Knowledge Base RAG

Implements a three-level chunking strategy for large documents:
- Level 1 (Summary): Generated summaries of major sections
- Level 2 (Section): Full section content, ~1000-2000 tokens
- Level 3 (Paragraph): Individual paragraphs, ~200-500 tokens

The hierarchy enables:
1. High-level relevance matching via summaries
2. Detailed context when sections are relevant
3. Precise citations to specific paragraphs
"""

import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from .document_loaders import DocumentSection, LoadedDocument

logger = logging.getLogger(__name__)


@dataclass
class ChunkConfig:
    """Configuration for chunking parameters."""

    # Target sizes (in characters, roughly 4 chars per token)
    paragraph_chunk_size: int = 2000  # ~500 tokens
    paragraph_chunk_overlap: int = 200  # ~50 tokens overlap
    section_max_size: int = 8000  # ~2000 tokens
    min_chunk_size: int = 100  # Don't create tiny chunks

    # Summary generation
    generate_summaries: bool = True
    summary_max_length: int = 500  # Max chars for summaries


@dataclass
class DocumentChunk:
    """
    Represents a chunk of document content.

    Used as intermediate representation before database storage.
    """

    content: str
    chunk_type: str  # "summary", "section", "paragraph"
    chunk_index: int
    metadata: dict = field(default_factory=dict)
    parent_index: Optional[int] = None  # Index of parent chunk

    @property
    def char_count(self) -> int:
        return len(self.content)


class HierarchicalChunker:
    """
    Chunker that creates hierarchical document chunks.

    Flow:
    1. Process sections from LoadedDocument
    2. For large sections: split into paragraph chunks
    3. Create section-level chunks
    4. Optionally generate summary chunks

    The parent_index field links chunks:
    paragraph -> section -> summary
    """

    def __init__(self, config: Optional[ChunkConfig] = None):
        self.config = config or ChunkConfig()

    def chunk_document(self, document: LoadedDocument) -> list[DocumentChunk]:
        """
        Create hierarchical chunks from a loaded document.

        Returns list of DocumentChunk with parent_index linking to hierarchy.
        """
        logger.info(
            f"Chunking document: {document.metadata.get('title', 'Untitled')}"
        )

        chunks: list[DocumentChunk] = []
        chunk_index = 0

        # If document has no sections, treat entire content as one section
        if not document.sections:
            logger.debug("Document has no sections, treating as single section")
            section = DocumentSection(
                title="Content",
                content=document.content,
                level=0,
            )
            document = LoadedDocument(
                content=document.content,
                metadata=document.metadata,
                sections=[section],
                raw_pages=document.raw_pages,
            )

        # Process each section
        for section in document.sections:
            section_chunks, chunk_index = self._process_section(
                section=section,
                document_metadata=document.metadata,
                start_index=chunk_index,
            )
            chunks.extend(section_chunks)

        # Generate document-level summary if enabled
        if self.config.generate_summaries and len(chunks) > 1:
            summary_chunk = self._create_document_summary(
                document=document,
                chunk_index=chunk_index,
            )
            if summary_chunk:
                chunks.append(summary_chunk)

        logger.info(f"Created {len(chunks)} chunks for document")
        return chunks

    def _process_section(
        self,
        section: DocumentSection,
        document_metadata: dict,
        start_index: int,
        parent_summary_index: Optional[int] = None,
    ) -> tuple[list[DocumentChunk], int]:
        """
        Process a single section into chunks.

        Returns (chunks, next_index).
        """
        chunks: list[DocumentChunk] = []
        current_index = start_index

        content = section.content.strip()
        if not content or len(content) < self.config.min_chunk_size:
            return chunks, current_index

        # Create section metadata
        section_meta = {
            "section_title": section.title,
            "section_level": section.level,
        }
        if section.start_page:
            section_meta["start_page"] = section.start_page
        if section.end_page:
            section_meta["end_page"] = section.end_page

        # If section is small enough, create single chunk
        if len(content) <= self.config.section_max_size:
            chunk = DocumentChunk(
                content=content,
                chunk_type="section",
                chunk_index=current_index,
                metadata=section_meta,
                parent_index=parent_summary_index,
            )
            chunks.append(chunk)
            current_index += 1
        else:
            # Large section: create section chunk + paragraph sub-chunks
            # First, create section-level chunk (might be truncated or summary)
            section_chunk_index = current_index
            current_index += 1

            # Split into paragraph chunks
            paragraph_chunks = self._split_into_paragraphs(
                content=content,
                section_meta=section_meta,
                start_index=current_index,
                parent_index=section_chunk_index,
            )

            # Create section chunk with overview
            section_overview = self._create_section_overview(section, content)
            section_chunk = DocumentChunk(
                content=section_overview,
                chunk_type="section",
                chunk_index=section_chunk_index,
                metadata={
                    **section_meta,
                    "paragraph_count": len(paragraph_chunks),
                    "is_overview": True,
                },
                parent_index=parent_summary_index,
            )
            chunks.append(section_chunk)
            chunks.extend(paragraph_chunks)
            current_index += len(paragraph_chunks)

        return chunks, current_index

    def _split_into_paragraphs(
        self,
        content: str,
        section_meta: dict,
        start_index: int,
        parent_index: int,
    ) -> list[DocumentChunk]:
        """Split content into paragraph-sized chunks with overlap."""
        chunks: list[DocumentChunk] = []

        # First try splitting by natural paragraph breaks
        paragraphs = re.split(r"\n\s*\n", content)

        # Merge small paragraphs, split large ones
        current_chunk = ""
        current_index = start_index
        para_num = 0

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            # If adding this paragraph exceeds chunk size
            if current_chunk and len(current_chunk) + len(para) + 2 > self.config.paragraph_chunk_size:
                # Save current chunk
                if len(current_chunk) >= self.config.min_chunk_size:
                    para_num += 1
                    chunk = DocumentChunk(
                        content=current_chunk,
                        chunk_type="paragraph",
                        chunk_index=current_index,
                        metadata={
                            **section_meta,
                            "paragraph_num": para_num,
                        },
                        parent_index=parent_index,
                    )
                    chunks.append(chunk)
                    current_index += 1

                    # Keep overlap from end of previous chunk
                    if self.config.paragraph_chunk_overlap > 0:
                        overlap = current_chunk[-self.config.paragraph_chunk_overlap :]
                        current_chunk = overlap + "\n\n" + para
                    else:
                        current_chunk = para
                else:
                    current_chunk = current_chunk + "\n\n" + para if current_chunk else para
            else:
                current_chunk = current_chunk + "\n\n" + para if current_chunk else para

            # Handle very large paragraphs
            if len(current_chunk) > self.config.paragraph_chunk_size * 1.5:
                # Force split at sentence boundaries
                split_chunks = self._split_large_text(
                    text=current_chunk,
                    section_meta=section_meta,
                    start_index=current_index,
                    parent_index=parent_index,
                    para_num_start=para_num + 1,
                )
                chunks.extend(split_chunks)
                current_index += len(split_chunks)
                para_num += len(split_chunks)
                current_chunk = ""

        # Don't forget the last chunk
        if current_chunk and len(current_chunk) >= self.config.min_chunk_size:
            para_num += 1
            chunk = DocumentChunk(
                content=current_chunk,
                chunk_type="paragraph",
                chunk_index=current_index,
                metadata={
                    **section_meta,
                    "paragraph_num": para_num,
                },
                parent_index=parent_index,
            )
            chunks.append(chunk)

        return chunks

    def _split_large_text(
        self,
        text: str,
        section_meta: dict,
        start_index: int,
        parent_index: int,
        para_num_start: int,
    ) -> list[DocumentChunk]:
        """Split large text at sentence boundaries."""
        chunks: list[DocumentChunk] = []

        # Split at sentence endings
        sentences = re.split(r"(?<=[.!?])\s+", text)

        current_chunk = ""
        current_index = start_index
        para_num = para_num_start

        for sentence in sentences:
            if len(current_chunk) + len(sentence) + 1 > self.config.paragraph_chunk_size:
                if current_chunk and len(current_chunk) >= self.config.min_chunk_size:
                    chunk = DocumentChunk(
                        content=current_chunk.strip(),
                        chunk_type="paragraph",
                        chunk_index=current_index,
                        metadata={
                            **section_meta,
                            "paragraph_num": para_num,
                        },
                        parent_index=parent_index,
                    )
                    chunks.append(chunk)
                    current_index += 1
                    para_num += 1
                    current_chunk = sentence
                else:
                    current_chunk = current_chunk + " " + sentence if current_chunk else sentence
            else:
                current_chunk = current_chunk + " " + sentence if current_chunk else sentence

        # Last chunk
        if current_chunk and len(current_chunk) >= self.config.min_chunk_size:
            chunk = DocumentChunk(
                content=current_chunk.strip(),
                chunk_type="paragraph",
                chunk_index=current_index,
                metadata={
                    **section_meta,
                    "paragraph_num": para_num,
                },
                parent_index=parent_index,
            )
            chunks.append(chunk)

        return chunks

    def _create_section_overview(self, section: DocumentSection, content: str) -> str:
        """Create an overview/intro for a large section."""
        # Use section title and first portion of content
        overview_parts = [f"## {section.title}"]

        # Take first few paragraphs or sentences
        paragraphs = content.split("\n\n")[:2]
        intro = "\n\n".join(paragraphs)

        if len(intro) > self.config.section_max_size // 2:
            # Truncate to sentences
            sentences = re.split(r"(?<=[.!?])\s+", intro)
            intro = ""
            for s in sentences:
                if len(intro) + len(s) > self.config.section_max_size // 2:
                    break
                intro += s + " "
            intro = intro.strip() + "..."

        overview_parts.append(intro)
        return "\n\n".join(overview_parts)

    def _create_document_summary(
        self,
        document: LoadedDocument,
        chunk_index: int,
    ) -> Optional[DocumentChunk]:
        """Create a document-level summary chunk."""
        title = document.metadata.get("title", "Document")

        # Collect section titles for summary
        section_titles = [s.title for s in document.sections if s.title]

        # Create summary content
        summary_parts = [f"# {title}"]

        if section_titles:
            summary_parts.append("## Contents")
            for st in section_titles[:20]:  # Limit to first 20 sections
                summary_parts.append(f"- {st}")

        # Add brief intro from first section
        if document.sections and document.sections[0].content:
            first_content = document.sections[0].content[:500]
            if len(document.sections[0].content) > 500:
                first_content += "..."
            summary_parts.append("\n## Overview")
            summary_parts.append(first_content)

        summary_content = "\n".join(summary_parts)

        if len(summary_content) < self.config.min_chunk_size:
            return None

        return DocumentChunk(
            content=summary_content,
            chunk_type="summary",
            chunk_index=chunk_index,
            metadata={
                "document_title": title,
                "section_count": len(document.sections),
                "is_document_summary": True,
            },
            parent_index=None,  # Top-level chunk
        )


def chunk_document(
    document: LoadedDocument,
    config: Optional[ChunkConfig] = None,
) -> list[DocumentChunk]:
    """Convenience function to chunk a document."""
    chunker = HierarchicalChunker(config)
    return chunker.chunk_document(document)
