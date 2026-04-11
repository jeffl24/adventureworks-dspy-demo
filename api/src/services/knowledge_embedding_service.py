"""
Knowledge Embedding Service for RAG Retrieval

Provides semantic search over knowledge base chunks using pgvector.
Follows the same patterns as FactEmbeddingService for consistency.

Features:
- Semantic similarity search with configurable threshold
- Chunk type filtering (summary, section, paragraph)
- Context expansion via parent chunks
- Document-level retrieval
"""

import asyncio
import logging
from functools import lru_cache
from typing import Optional

from sentence_transformers import SentenceTransformer
from sqlalchemy import text
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from ..app_config.environment import (
    KNOWLEDGE_EMBEDDING_MODEL,
    KNOWLEDGE_EMBEDDING_DIMENSION,
    KNOWLEDGE_SIMILARITY_THRESHOLD,
    KNOWLEDGE_MAX_RESULTS,
)
from ..db.knowledge_models import KnowledgeChunk, KnowledgeDocument, ChunkWithSimilarity

logger = logging.getLogger(__name__)


class KnowledgeEmbeddingService:
    """
    Service for semantic search over knowledge base documents.

    Uses the same embedding model as the fact system for consistency
    in vector space representation.
    """

    def __init__(self):
        self._model: Optional[SentenceTransformer] = None
        self._model_lock = asyncio.Lock()

    async def get_model(self) -> SentenceTransformer:
        """Lazy load the embedding model."""
        if self._model is None:
            async with self._model_lock:
                if self._model is None:
                    logger.info(f"Loading embedding model: {KNOWLEDGE_EMBEDDING_MODEL}")
                    loop = asyncio.get_event_loop()
                    self._model = await loop.run_in_executor(
                        None, lambda: SentenceTransformer(KNOWLEDGE_EMBEDDING_MODEL)
                    )
                    logger.info("Knowledge embedding model loaded successfully")
        if self._model is None:
            raise RuntimeError("Failed to load embedding model")
        return self._model

    async def preload_model(self) -> None:
        """Preload the embedding model during startup."""
        logger.info("Preloading knowledge embedding model...")
        try:
            await self.get_model()
            logger.info("Knowledge embedding model preloaded successfully")
        except Exception as e:
            logger.error(f"Failed to preload knowledge embedding model: {e}")

    async def generate_embedding(self, text: str) -> list[float]:
        """Generate embedding for a given text."""
        if not text.strip():
            raise ValueError("Text cannot be empty")

        model = await self.get_model()
        loop = asyncio.get_event_loop()
        embedding = await loop.run_in_executor(
            None, lambda: model.encode([text.strip()])[0].tolist()
        )

        if len(embedding) != KNOWLEDGE_EMBEDDING_DIMENSION:
            logger.warning(
                f"Expected embedding dimension {KNOWLEDGE_EMBEDDING_DIMENSION}, "
                f"got {len(embedding)}"
            )

        return embedding

    async def find_relevant_chunks(
        self,
        session: AsyncSession,
        query_text: str,
        limit: int = KNOWLEDGE_MAX_RESULTS,
        threshold: float = KNOWLEDGE_SIMILARITY_THRESHOLD,
        chunk_types: Optional[list[str]] = None,
        document_ids: Optional[list[int]] = None,
    ) -> list[tuple[KnowledgeChunk, KnowledgeDocument, float]]:
        """
        Find relevant knowledge chunks using semantic search.

        Args:
            session: Database session
            query_text: User query to match
            limit: Maximum results to return
            threshold: Minimum similarity threshold (0-1)
            chunk_types: Filter by chunk types (e.g., ["paragraph", "section"])
            document_ids: Filter by specific document IDs

        Returns:
            List of (chunk, document, similarity) tuples sorted by similarity
        """
        query_embedding = await self.generate_embedding(query_text)
        embedding_str = f"[{','.join(map(str, query_embedding))}]"

        # Build dynamic WHERE clause
        conditions = [
            "d.is_active = true",
            "c.embedding IS NOT NULL",
            f"(1 - (c.embedding <=> '{embedding_str}')) >= {threshold}",
        ]

        if chunk_types:
            types_str = ", ".join(f"'{t}'" for t in chunk_types)
            conditions.append(f"c.chunk_type IN ({types_str})")

        if document_ids:
            ids_str = ", ".join(str(id) for id in document_ids)
            conditions.append(f"c.document_id IN ({ids_str})")

        where_clause = " AND ".join(conditions)

        query = text(f"""
            SELECT
                c.id, c.document_id, c.chunk_index, c.content, c.chunk_type,
                c.chunk_metadata, c.parent_chunk_id, c.created_at, c.embedding,
                d.id as doc_id, d.filename, d.file_path, d.file_type, d.title,
                d.file_hash, d.total_chunks, d.is_active, d.created_at as doc_created_at,
                d.updated_at as doc_updated_at,
                (1 - (c.embedding <=> '{embedding_str}')) as similarity
            FROM knowledgechunk c
            JOIN knowledgedocument d ON c.document_id = d.id
            WHERE {where_clause}
            ORDER BY c.embedding <=> '{embedding_str}'
            LIMIT {limit}
        """)

        try:
            result = await session.connection()
            rows = await result.execute(query)
            rows = rows.fetchall()
        except Exception as e:
            logger.error(f"Error executing knowledge search: {e}")
            return []

        results = []
        for row in rows:
            chunk = KnowledgeChunk(
                id=row.id,
                document_id=row.document_id,
                chunk_index=row.chunk_index,
                content=row.content,
                chunk_type=row.chunk_type,
                chunk_metadata=row.chunk_metadata,
                parent_chunk_id=row.parent_chunk_id,
                created_at=row.created_at,
                embedding=row.embedding,
            )
            document = KnowledgeDocument(
                id=row.doc_id,
                filename=row.filename,
                file_path=row.file_path,
                file_type=row.file_type,
                title=row.title,
                file_hash=row.file_hash,
                total_chunks=row.total_chunks,
                is_active=row.is_active,
                created_at=row.doc_created_at,
                updated_at=row.doc_updated_at,
            )
            results.append((chunk, document, row.similarity))

        logger.debug(f"Found {len(results)} relevant chunks for query")
        return results

    async def get_chunk_with_context(
        self,
        session: AsyncSession,
        chunk_id: int,
    ) -> Optional[tuple[KnowledgeChunk, Optional[KnowledgeChunk], KnowledgeDocument]]:
        """
        Get a chunk with its parent chunk for expanded context.

        Returns (chunk, parent_chunk, document) or None if not found.
        """
        # Get the chunk
        result = await session.exec(
            select(KnowledgeChunk).where(KnowledgeChunk.id == chunk_id)
        )
        chunk = result.first()

        if not chunk:
            return None

        # Get the document
        doc_result = await session.exec(
            select(KnowledgeDocument).where(KnowledgeDocument.id == chunk.document_id)
        )
        document = doc_result.first()

        if not document:
            return None

        # Get parent chunk if exists
        parent_chunk = None
        if chunk.parent_chunk_id:
            parent_result = await session.exec(
                select(KnowledgeChunk).where(
                    KnowledgeChunk.id == chunk.parent_chunk_id
                )
            )
            parent_chunk = parent_result.first()

        return chunk, parent_chunk, document

    async def get_document_chunks(
        self,
        session: AsyncSession,
        document_id: int,
        chunk_type: Optional[str] = None,
    ) -> list[KnowledgeChunk]:
        """Get all chunks for a document, optionally filtered by type."""
        query = select(KnowledgeChunk).where(
            KnowledgeChunk.document_id == document_id
        )
        if chunk_type:
            query = query.where(KnowledgeChunk.chunk_type == chunk_type)

        query = query.order_by(KnowledgeChunk.chunk_index)

        result = await session.exec(query)
        return list(result.all())

    async def get_document_summary(
        self,
        session: AsyncSession,
        document_id: int,
    ) -> Optional[str]:
        """Get the summary chunk content for a document."""
        result = await session.exec(
            select(KnowledgeChunk).where(
                KnowledgeChunk.document_id == document_id,
                KnowledgeChunk.chunk_type == "summary",
            )
        )
        summary_chunk = result.first()

        if summary_chunk:
            return summary_chunk.content
        return None


# Global singleton instance
@lru_cache(maxsize=1)
def get_knowledge_embedding_service() -> KnowledgeEmbeddingService:
    """Get the global knowledge embedding service instance."""
    return KnowledgeEmbeddingService()
