"""
Knowledge Base Models for RAG System

This module defines the database models for storing knowledge documents and their
chunked embeddings for retrieval-augmented generation (RAG).

Architecture:
- KnowledgeDocument: Stores document metadata (filename, hash, etc.)
- KnowledgeChunk: Stores document chunks with embeddings for semantic search

The hierarchical chunking strategy uses parent_chunk_id to link:
- Section summaries (Level 1) -> None parent
- Section chunks (Level 2) -> Points to summary
- Paragraph chunks (Level 3) -> Points to section
"""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, DateTime, ForeignKey, Index, String, Text, Integer, Boolean, JSON
from sqlmodel import Field, Relationship, SQLModel

logger = logging.getLogger(__name__)


class KnowledgeDocumentBase(SQLModel):
    """Base model for knowledge documents."""

    filename: str = Field(
        sa_column=Column("filename", String(255), nullable=False),
        description="Original filename of the document"
    )
    file_path: str = Field(
        sa_column=Column("file_path", String(500), nullable=False, unique=True),
        description="Relative path from knowledge folder"
    )
    file_type: str = Field(
        sa_column=Column("file_type", String(10), nullable=False),
        description="File extension: pdf, md, txt"
    )
    title: Optional[str] = Field(
        default=None,
        sa_column=Column("title", String(500), nullable=True),
        description="Extracted or inferred document title"
    )
    file_hash: str = Field(
        sa_column=Column("file_hash", String(64), nullable=False),
        description="SHA256 hash for change detection"
    )
    total_chunks: int = Field(
        default=0,
        sa_column=Column("total_chunks", Integer, nullable=False, default=0),
        description="Number of chunks created from this document"
    )
    is_active: bool = Field(
        default=True,
        sa_column=Column("is_active", Boolean, nullable=False, default=True),
        description="Soft delete flag - False if file was removed"
    )


class KnowledgeDocument(KnowledgeDocumentBase, table=True):
    """
    Stores metadata about knowledge base documents.

    Each document in the api/src/knowledge/ folder gets one record here.
    The file_hash is used to detect changes and trigger re-indexing.
    """

    id: Optional[int] = Field(default=None, nullable=False, primary_key=True)

    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            "created_at", DateTime, nullable=False, default=datetime.utcnow
        ),
    )
    updated_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            "updated_at",
            DateTime,
            nullable=False,
            default=datetime.utcnow,
            onupdate=datetime.utcnow,
        ),
    )

    # Relationship to chunks
    chunks: List["KnowledgeChunk"] = Relationship(
        back_populates="document",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )

    __table_args__ = (
        Index("ix_knowledgedocument_filename", "filename"),
        Index("ix_knowledgedocument_file_hash", "file_hash"),
        Index("ix_knowledgedocument_is_active", "is_active"),
        Index("ix_knowledgedocument_file_path", "file_path"),
    )


class KnowledgeChunkBase(SQLModel):
    """Base model for document chunks."""

    chunk_index: int = Field(
        sa_column=Column("chunk_index", Integer, nullable=False),
        description="Order of chunk within document"
    )
    content: str = Field(
        sa_column=Column("content", Text, nullable=False),
        description="Text content of the chunk"
    )
    chunk_type: str = Field(
        sa_column=Column("chunk_type", String(20), nullable=False),
        description="Type: 'summary', 'section', 'paragraph'"
    )
    chunk_metadata: Optional[Dict[str, Any]] = Field(
        default=None,
        sa_column=Column("chunk_metadata", JSON, nullable=True),
        description="Additional metadata: page_number, section_title, etc."
    )


class KnowledgeChunk(KnowledgeChunkBase, table=True):
    """
    Stores document chunks with embeddings for semantic search.

    Hierarchical structure:
    - chunk_type='summary': Document/section summaries (Level 1)
    - chunk_type='section': Full section content (Level 2)
    - chunk_type='paragraph': Individual paragraphs (Level 3)

    The parent_chunk_id creates a tree structure for context expansion:
    paragraph -> section -> summary
    """

    id: Optional[int] = Field(default=None, nullable=False, primary_key=True)

    document_id: int = Field(
        sa_column=Column(
            "document_id",
            Integer,
            ForeignKey("knowledgedocument.id", ondelete="CASCADE"),
            nullable=False
        )
    )

    parent_chunk_id: Optional[int] = Field(
        default=None,
        sa_column=Column(
            "parent_chunk_id",
            Integer,
            ForeignKey("knowledgechunk.id", ondelete="SET NULL"),
            nullable=True
        ),
        description="Parent chunk for hierarchical context"
    )

    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            "created_at", DateTime, nullable=False, default=datetime.utcnow
        ),
    )

    # 768-dimensional embedding vector (same as fact system)
    embedding: List[float] = Field(
        sa_column=Column("embedding", Vector(768), nullable=False)
    )

    # Relationships
    document: Optional[KnowledgeDocument] = Relationship(back_populates="chunks")

    # Self-referential relationship for parent/children
    parent: Optional["KnowledgeChunk"] = Relationship(
        back_populates="children",
        sa_relationship_kwargs={
            "remote_side": "KnowledgeChunk.id",
            "foreign_keys": "[KnowledgeChunk.parent_chunk_id]"
        }
    )
    children: List["KnowledgeChunk"] = Relationship(
        back_populates="parent",
        sa_relationship_kwargs={
            "foreign_keys": "[KnowledgeChunk.parent_chunk_id]"
        }
    )

    __table_args__ = (
        Index("ix_knowledgechunk_document_id", "document_id"),
        Index("ix_knowledgechunk_chunk_type", "chunk_type"),
        Index("ix_knowledgechunk_parent_chunk_id", "parent_chunk_id"),
        # Note: pgvector index will be created in migration with specific parameters
    )


# Pydantic models for API responses
class KnowledgeDocumentRead(KnowledgeDocumentBase):
    """Response model for knowledge document."""
    id: int
    created_at: datetime
    updated_at: datetime


class KnowledgeChunkRead(KnowledgeChunkBase):
    """Response model for knowledge chunk (without embedding)."""
    id: int
    document_id: int
    parent_chunk_id: Optional[int]
    created_at: datetime


class ChunkWithSimilarity(KnowledgeChunkRead):
    """Chunk with similarity score from vector search."""
    similarity: float
    document_title: Optional[str] = None
    document_filename: str = ""
