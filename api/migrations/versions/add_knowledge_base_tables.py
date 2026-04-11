"""add_knowledge_base_tables

Revision ID: b7f3a2c91e45
Revises: add_chat_history_table
Create Date: 2025-01-23 10:00:00.000000

This migration adds the Knowledge Base RAG system tables:
- knowledgedocument: Stores document metadata (filename, hash, etc.)
- knowledgechunk: Stores document chunks with embeddings for semantic search
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


# revision identifiers, used by Alembic.
revision: str = "b7f3a2c91e45"
down_revision: Union[str, None] = "add_chat_history_table"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # pgvector extension should already be enabled from fact system migration
    # but we'll ensure it exists just in case
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # Create knowledgedocument table
    op.create_table(
        "knowledgedocument",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("file_type", sa.String(length=10), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=True),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("total_chunks", sa.Integer(), nullable=False, default=0),
        sa.Column("is_active", sa.Boolean(), nullable=False, default=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("file_path", name="uq_knowledgedocument_file_path"),
    )

    # Create indexes for knowledgedocument
    op.create_index(
        "ix_knowledgedocument_filename",
        "knowledgedocument",
        ["filename"],
        unique=False,
    )
    op.create_index(
        "ix_knowledgedocument_file_hash",
        "knowledgedocument",
        ["file_hash"],
        unique=False,
    )
    op.create_index(
        "ix_knowledgedocument_is_active",
        "knowledgedocument",
        ["is_active"],
        unique=False,
    )
    op.create_index(
        "ix_knowledgedocument_file_path",
        "knowledgedocument",
        ["file_path"],
        unique=False,
    )

    # Create knowledgechunk table
    op.create_table(
        "knowledgechunk",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("parent_chunk_id", sa.Integer(), nullable=True),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("chunk_type", sa.String(length=20), nullable=False),
        sa.Column("chunk_metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("embedding", Vector(dim=768), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["knowledgedocument.id"],
            name="fk_knowledgechunk_document_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_chunk_id"],
            ["knowledgechunk.id"],
            name="fk_knowledgechunk_parent_chunk_id",
            ondelete="SET NULL",
        ),
    )

    # Create indexes for knowledgechunk
    op.create_index(
        "ix_knowledgechunk_document_id",
        "knowledgechunk",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        "ix_knowledgechunk_chunk_type",
        "knowledgechunk",
        ["chunk_type"],
        unique=False,
    )
    op.create_index(
        "ix_knowledgechunk_parent_chunk_id",
        "knowledgechunk",
        ["parent_chunk_id"],
        unique=False,
    )

    # Note: Vector indexes (IVFFlat/HNSW) are NOT created in this migration
    # to avoid connection timeout issues. Same approach as fact system.
    #
    # To create the vector index later (after tables have data), run:
    #
    # CREATE INDEX ix_knowledgechunk_embedding ON knowledgechunk
    #   USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
    #
    # Or for HNSW (better for real-time updates):
    #
    # CREATE INDEX ix_knowledgechunk_embedding ON knowledgechunk
    #   USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);


def downgrade() -> None:
    # Drop vector index if it exists
    op.execute("DROP INDEX IF EXISTS ix_knowledgechunk_embedding")

    # Drop indexes
    op.drop_index("ix_knowledgechunk_parent_chunk_id", table_name="knowledgechunk")
    op.drop_index("ix_knowledgechunk_chunk_type", table_name="knowledgechunk")
    op.drop_index("ix_knowledgechunk_document_id", table_name="knowledgechunk")

    # Drop knowledgechunk table
    op.drop_table("knowledgechunk")

    # Drop knowledgedocument indexes
    op.drop_index("ix_knowledgedocument_file_path", table_name="knowledgedocument")
    op.drop_index("ix_knowledgedocument_is_active", table_name="knowledgedocument")
    op.drop_index("ix_knowledgedocument_file_hash", table_name="knowledgedocument")
    op.drop_index("ix_knowledgedocument_filename", table_name="knowledgedocument")

    # Drop knowledgedocument table
    op.drop_table("knowledgedocument")
