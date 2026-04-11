import logging
from typing import List, Optional, Tuple
import asyncio
from functools import lru_cache

from sentence_transformers import SentenceTransformer
from sqlalchemy import text
from sqlmodel.ext.asyncio.session import AsyncSession

from ..app_config.environment import (
    FACT_EMBEDDING_MODEL,
    FACT_EMBEDDING_DIMENSION,
    FACT_SIMILARITY_THRESHOLD,
)
from ..db.models import AtomicFact, FactLearningQueue

logger = logging.getLogger(__name__)


class FactEmbeddingService:
    """Service for generating and managing embeddings for the fact system."""

    def __init__(self):
        self._model: Optional[SentenceTransformer] = None
        self._model_lock = asyncio.Lock()

    async def get_model(self) -> SentenceTransformer:
        """Lazy load the embedding model."""
        if self._model is None:
            async with self._model_lock:
                if self._model is None:
                    logger.info(f"Loading embedding model: {FACT_EMBEDDING_MODEL}")
                    # Run model loading in thread pool to avoid blocking
                    loop = asyncio.get_event_loop()
                    self._model = await loop.run_in_executor(
                        None, lambda: SentenceTransformer(FACT_EMBEDDING_MODEL)
                    )
                    logger.info("Embedding model loaded successfully")
        if self._model is None:
            raise RuntimeError("Failed to load embedding model")
        return self._model

    async def preload_model(self) -> None:
        """Preload the embedding model during startup."""
        logger.info("Preloading embedding model for fact system...")
        try:
            await self.get_model()
            logger.info("Embedding model preloaded successfully")
        except Exception as e:
            logger.error(f"Failed to preload embedding model: {e}")
            # Let the app start even if model loading fails
            # We'll retry loading the model on first use

    async def generate_embedding(self, text: str) -> List[float]:
        """Generate embedding for a given text."""
        if not text.strip():
            raise ValueError("Text cannot be empty")

        model = await self.get_model()

        # Run embedding generation in thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        embedding = await loop.run_in_executor(
            None, lambda: model.encode([text.strip()])[0].tolist()
        )

        # Validate embedding dimension
        if len(embedding) != FACT_EMBEDDING_DIMENSION:
            logger.warning(
                f"Expected embedding dimension {FACT_EMBEDDING_DIMENSION}, "
                f"got {len(embedding)}"
            )

        return embedding

    async def find_similar_facts(
        self,
        session: AsyncSession,
        query_text: str,
        limit: int = 10,
        threshold: float = FACT_SIMILARITY_THRESHOLD,
    ) -> List[Tuple[AtomicFact, float]]:
        """Find similar atomic facts using semantic search."""
        query_embedding = await self.generate_embedding(query_text)

        # Convert embedding to string format for pgvector
        embedding_str = f"[{','.join(map(str, query_embedding))}]"

        # Use pgvector cosine similarity search
        query = text(
            """
            SELECT *, (1 - (embedding <=> :embedding)) as similarity 
            FROM atomicfact 
            WHERE is_active = true 
              AND embedding IS NOT NULL
              AND (1 - (embedding <=> :embedding)) >= :threshold 
            ORDER BY embedding <=> :embedding 
            LIMIT :limit
        """
        )

        try:
            # Use the underlying connection for raw SQL
            result = await session.connection()
            rows = await result.execute(
                query,
                {"embedding": embedding_str, "threshold": threshold, "limit": limit},
            )
            rows = rows.fetchall()
        except Exception as e:
            logger.error(f"Error executing similarity search for facts: {e}")
            return []

        facts_with_similarity = []
        for row in rows:
            # Convert row to AtomicFact object
            fact = AtomicFact(
                id=row.id,
                fact_text=row.fact_text,
                source=row.source,
                is_active=row.is_active,
                created_at=row.created_at,
                updated_at=row.updated_at,
                embedding=row.embedding,
            )
            facts_with_similarity.append((fact, row.similarity))

        return facts_with_similarity

    async def find_similar_queue_items(
        self,
        session: AsyncSession,
        query_text: str,
        limit: int = 5,
        threshold: float = FACT_SIMILARITY_THRESHOLD,
    ) -> List[Tuple[FactLearningQueue, float]]:
        """Find similar items in the learning queue to detect duplicates."""
        query_embedding = await self.generate_embedding(query_text)

        # Convert embedding to string format for pgvector
        embedding_str = f"[{','.join(map(str, query_embedding))}]"

        # Use pgvector cosine similarity search
        query = text(
            """
            SELECT *, (1 - (embedding <=> :embedding)) as similarity 
            FROM factlearningqueue 
            WHERE status = 'pending' 
              AND embedding IS NOT NULL
              AND (1 - (embedding <=> :embedding)) >= :threshold 
            ORDER BY embedding <=> :embedding 
            LIMIT :limit
        """
        )

        try:
            # Use the underlying connection for raw SQL
            result = await session.connection()
            rows = await result.execute(
                query,
                {"embedding": embedding_str, "threshold": threshold, "limit": limit},
            )
            rows = rows.fetchall()
        except Exception as e:
            logger.error(f"Error executing similarity search for queue items: {e}")
            return []

        queue_items_with_similarity = []
        for row in rows:
            # Convert row to FactLearningQueue object
            queue_item = FactLearningQueue(
                id=row.id,
                fact_text=row.fact_text,
                source_session_id=row.source_session_id,
                source_context=row.source_context,
                status=row.status,
                reviewed_by=row.reviewed_by,
                review_notes=row.review_notes,
                created_at=row.created_at,
                reviewed_at=row.reviewed_at,
                embedding=row.embedding,
            )
            queue_items_with_similarity.append((queue_item, row.similarity))

        return queue_items_with_similarity

    async def update_fact_embedding(
        self, session: AsyncSession, fact: AtomicFact
    ) -> AtomicFact:
        """Update the embedding for an atomic fact."""
        embedding = await self.generate_embedding(fact.fact_text)
        fact.embedding = embedding

        session.add(fact)
        await session.commit()
        await session.refresh(fact)

        return fact

    async def update_queue_item_embedding(
        self, session: AsyncSession, queue_item: FactLearningQueue
    ) -> FactLearningQueue:
        """Update the embedding for a learning queue item."""
        embedding = await self.generate_embedding(queue_item.fact_text)
        queue_item.embedding = embedding

        session.add(queue_item)
        await session.commit()
        await session.refresh(queue_item)

        return queue_item

    async def create_fact(
        self, fact_text: str, source: Optional[str] = None, is_active: bool = True
    ) -> AtomicFact:
        """Create an AtomicFact with embedding computed upfront."""
        embedding = await self.generate_embedding(fact_text)
        return AtomicFact(
            fact_text=fact_text, source=source, is_active=is_active, embedding=embedding
        )

    async def create_queue_item(
        self,
        fact_text: str,
        source_session_id: Optional[str] = None,
        source_context: Optional[str] = None,
        status: str = "pending",
    ) -> FactLearningQueue:
        """Create a FactLearningQueue with embedding computed upfront."""
        embedding = await self.generate_embedding(fact_text)
        return FactLearningQueue(
            fact_text=fact_text,
            source_session_id=source_session_id,
            source_context=source_context,
            status=status,
            embedding=embedding,
        )


# Global singleton instance
@lru_cache(maxsize=1)
def get_embedding_service() -> FactEmbeddingService:
    """Get the global embedding service instance."""
    return FactEmbeddingService()
