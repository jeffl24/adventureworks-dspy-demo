"""
Knowledge Base Ingestion Service

Handles the complete document ingestion pipeline:
1. Scanning the knowledge folder for supported files
2. Detecting new/changed documents via SHA256 hash comparison
3. Processing documents: load -> chunk -> embed -> store
4. Background indexing on app startup (non-blocking)

The service maintains document state in the database to enable
incremental updates - only changed documents are re-processed.
"""

import asyncio
import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlalchemy import text
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from ..app_config.environment import (
    ENABLE_KNOWLEDGE_SYSTEM,
    KNOWLEDGE_FOLDER_PATH,
    KNOWLEDGE_CHUNK_SIZE,
    KNOWLEDGE_CHUNK_OVERLAP,
    KNOWLEDGE_EMBEDDING_MODEL,
    KNOWLEDGE_EMBEDDING_DIMENSION,
)
from ..db.db import AsyncSessionLocal
from ..db.knowledge_models import KnowledgeDocument, KnowledgeChunk
from .document_loaders import DocumentLoaderFactory, LoadedDocument
from .knowledge_chunking import (
    HierarchicalChunker,
    ChunkConfig,
    DocumentChunk,
)

logger = logging.getLogger(__name__)


@dataclass
class IngestionReport:
    """Summary of ingestion run."""

    documents_scanned: int = 0
    documents_added: int = 0
    documents_updated: int = 0
    documents_removed: int = 0
    chunks_created: int = 0
    errors: list[str] = None

    def __post_init__(self):
        if self.errors is None:
            self.errors = []

    @property
    def success(self) -> bool:
        return len(self.errors) == 0

    def __str__(self) -> str:
        return (
            f"IngestionReport: scanned={self.documents_scanned}, "
            f"added={self.documents_added}, updated={self.documents_updated}, "
            f"removed={self.documents_removed}, chunks={self.chunks_created}, "
            f"errors={len(self.errors)}"
        )


class KnowledgeEmbedder:
    """
    Embedding generator for knowledge chunks.

    Uses the same sentence-transformers model as the fact system
    for consistency in vector space.
    """

    def __init__(self):
        self._model = None
        self._model_lock = asyncio.Lock()

    async def get_model(self):
        """Lazy load the embedding model."""
        if self._model is None:
            async with self._model_lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    logger.info(f"Loading embedding model: {KNOWLEDGE_EMBEDDING_MODEL}")
                    loop = asyncio.get_event_loop()
                    self._model = await loop.run_in_executor(
                        None, lambda: SentenceTransformer(KNOWLEDGE_EMBEDDING_MODEL)
                    )
                    logger.info("Embedding model loaded successfully")
        return self._model

    async def generate_embedding(self, text: str) -> list[float]:
        """Generate embedding for text."""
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

    async def generate_embeddings_batch(
        self, texts: list[str], batch_size: int = 32
    ) -> list[list[float]]:
        """Generate embeddings for multiple texts efficiently."""
        model = await self.get_model()
        loop = asyncio.get_event_loop()

        all_embeddings = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            batch_embeddings = await loop.run_in_executor(
                None, lambda b=batch: model.encode(b).tolist()
            )
            all_embeddings.extend(batch_embeddings)

        return all_embeddings


class KnowledgeIngestionService:
    """
    Main service for document ingestion and indexing.

    Usage:
        service = KnowledgeIngestionService()
        report = await service.full_reindex()
    """

    def __init__(self, knowledge_folder: Optional[Path] = None):
        self.knowledge_folder = knowledge_folder or Path(KNOWLEDGE_FOLDER_PATH)
        self.loader_factory = DocumentLoaderFactory()
        self.chunker = HierarchicalChunker(
            ChunkConfig(
                paragraph_chunk_size=KNOWLEDGE_CHUNK_SIZE,
                paragraph_chunk_overlap=KNOWLEDGE_CHUNK_OVERLAP,
            )
        )
        self.embedder = KnowledgeEmbedder()
        self._indexing_in_progress = False
        self._indexing_task: Optional[asyncio.Task] = None

    def scan_knowledge_folder(self) -> list[Path]:
        """Find all supported files in the knowledge folder."""
        if not self.knowledge_folder.exists():
            logger.warning(f"Knowledge folder does not exist: {self.knowledge_folder}")
            return []

        files = []
        supported_extensions = self.loader_factory.supported_extensions

        for ext in supported_extensions:
            pattern = f"**/*{ext}"
            files.extend(self.knowledge_folder.glob(pattern))

        # Filter out hidden files and test folders
        files = [
            f for f in files
            if not any(part.startswith(".") for part in f.parts)
            and "test" not in f.parts  # Exclude test folders
        ]

        logger.info(f"Found {len(files)} documents in knowledge folder")
        return sorted(files)

    def compute_file_hash(self, file_path: Path) -> str:
        """Compute SHA256 hash of file for change detection."""
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        return sha256.hexdigest()

    def get_relative_path(self, file_path: Path) -> str:
        """Get path relative to knowledge folder."""
        try:
            return str(file_path.relative_to(self.knowledge_folder))
        except ValueError:
            return str(file_path)

    async def scan_knowledge_folder_async(self) -> list[Path]:
        """
        Find all supported files in the knowledge folder (non-blocking).

        Runs the filesystem scan in a thread pool to avoid blocking the event loop.
        """
        return await asyncio.to_thread(self.scan_knowledge_folder)

    async def compute_file_hash_async(self, file_path: Path) -> str:
        """
        Compute SHA256 hash of file without blocking the event loop.

        File I/O is moved to a thread pool executor.
        """
        return await asyncio.to_thread(self.compute_file_hash, file_path)

    async def needs_reindex(
        self, session: AsyncSession, file_path: Path
    ) -> tuple[bool, Optional[KnowledgeDocument]]:
        """
        Check if a file needs to be (re)indexed.

        Returns (needs_reindex, existing_document).
        """
        relative_path = self.get_relative_path(file_path)
        # Use async hash computation to avoid blocking event loop
        current_hash = await self.compute_file_hash_async(file_path)

        # Check for existing document
        result = await session.exec(
            select(KnowledgeDocument).where(
                KnowledgeDocument.file_path == relative_path
            )
        )
        existing = result.first()

        if existing is None:
            return True, None

        if existing.file_hash != current_hash:
            return True, existing

        return False, existing

    async def ingest_document(
        self,
        session: AsyncSession,
        file_path: Path,
        existing_doc: Optional[KnowledgeDocument] = None,
    ) -> tuple[KnowledgeDocument, int]:
        """
        Ingest a single document: load, chunk, embed, store.

        Returns (document, chunk_count).
        """
        relative_path = self.get_relative_path(file_path)
        # Use async hash computation to avoid blocking event loop
        file_hash = await self.compute_file_hash_async(file_path)

        logger.info(f"Ingesting document: {relative_path}")

        # Load document asynchronously to avoid blocking the event loop
        # This is critical for PDF files which use pdfplumber (blocking I/O)
        loaded_doc = await self.loader_factory.load_async(file_path)

        # Create chunks in thread pool to avoid blocking event loop
        # Chunking is CPU-bound string manipulation that can take time for large docs
        doc_chunks = await asyncio.to_thread(self.chunker.chunk_document, loaded_doc)

        # Generate embeddings in batch
        chunk_texts = [c.content for c in doc_chunks]
        embeddings = await self.embedder.generate_embeddings_batch(chunk_texts)

        # Delete existing chunks if updating
        if existing_doc:
            await session.exec(
                text(
                    "DELETE FROM knowledgechunk WHERE document_id = :doc_id"
                ).bindparams(doc_id=existing_doc.id)
            )
            # Update document metadata
            existing_doc.file_hash = file_hash
            existing_doc.title = loaded_doc.metadata.get("title")
            existing_doc.total_chunks = len(doc_chunks)
            existing_doc.updated_at = datetime.utcnow()
            existing_doc.is_active = True
            session.add(existing_doc)
            await session.flush()
            db_doc = existing_doc
        else:
            # Create new document
            db_doc = KnowledgeDocument(
                filename=file_path.name,
                file_path=relative_path,
                file_type=file_path.suffix.lower().lstrip("."),
                title=loaded_doc.metadata.get("title"),
                file_hash=file_hash,
                total_chunks=len(doc_chunks),
                is_active=True,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
            )
            session.add(db_doc)
            await session.flush()
            await session.refresh(db_doc)

        # Build index mapping for parent references
        chunk_index_to_db_id: dict[int, int] = {}

        # Create chunks in database (need to handle parent references)
        for doc_chunk, embedding in zip(doc_chunks, embeddings):
            db_chunk = KnowledgeChunk(
                document_id=db_doc.id,
                chunk_index=doc_chunk.chunk_index,
                content=doc_chunk.content,
                chunk_type=doc_chunk.chunk_type,
                chunk_metadata=doc_chunk.metadata,
                embedding=embedding,
                parent_chunk_id=None,  # Will update after all chunks created
                created_at=datetime.utcnow(),
            )
            session.add(db_chunk)
            await session.flush()
            await session.refresh(db_chunk)
            chunk_index_to_db_id[doc_chunk.chunk_index] = db_chunk.id

        # Update parent references
        for doc_chunk in doc_chunks:
            if doc_chunk.parent_index is not None:
                db_chunk_id = chunk_index_to_db_id[doc_chunk.chunk_index]
                parent_db_id = chunk_index_to_db_id.get(doc_chunk.parent_index)
                if parent_db_id:
                    await session.exec(
                        text(
                            "UPDATE knowledgechunk SET parent_chunk_id = :parent_id "
                            "WHERE id = :chunk_id"
                        ).bindparams(parent_id=parent_db_id, chunk_id=db_chunk_id)
                    )

        await session.commit()
        logger.info(f"Ingested {len(doc_chunks)} chunks for: {relative_path}")

        return db_doc, len(doc_chunks)

    async def remove_stale_documents(self, session: AsyncSession) -> int:
        """Mark documents as inactive if their files no longer exist."""
        # Get all active documents
        result = await session.exec(
            select(KnowledgeDocument).where(KnowledgeDocument.is_active == True)
        )
        active_docs = result.all()

        removed_count = 0
        for doc in active_docs:
            full_path = self.knowledge_folder / doc.file_path
            if not full_path.exists():
                logger.info(f"Marking stale document as inactive: {doc.file_path}")
                doc.is_active = False
                doc.updated_at = datetime.utcnow()
                session.add(doc)
                removed_count += 1

        if removed_count > 0:
            await session.commit()

        return removed_count

    async def full_reindex(self) -> IngestionReport:
        """
        Perform full reindex of knowledge folder.

        - Scans for all supported files
        - Adds new documents
        - Updates changed documents (by hash)
        - Marks removed documents as inactive

        All blocking operations are run in thread pools to avoid blocking
        the event loop, ensuring health checks and other requests are handled.
        """
        report = IngestionReport()

        if not ENABLE_KNOWLEDGE_SYSTEM:
            logger.info("Knowledge system disabled, skipping reindex")
            return report

        logger.info("Starting full knowledge base reindex")
        self._indexing_in_progress = True

        try:
            # Use async scan to avoid blocking event loop during filesystem traversal
            files = await self.scan_knowledge_folder_async()
            report.documents_scanned = len(files)

            async with AsyncSessionLocal() as session:
                # Process each file
                for i, file_path in enumerate(files):
                    # Yield control to event loop periodically to allow health checks
                    # and other requests to be processed during long indexing runs
                    if i > 0 and i % 3 == 0:
                        await asyncio.sleep(0)
                    try:
                        needs_index, existing = await self.needs_reindex(
                            session, file_path
                        )

                        if needs_index:
                            _, chunk_count = await self.ingest_document(
                                session, file_path, existing
                            )
                            report.chunks_created += chunk_count

                            if existing:
                                report.documents_updated += 1
                            else:
                                report.documents_added += 1
                        else:
                            logger.debug(f"Skipping unchanged: {file_path.name}")

                    except Exception as e:
                        error_msg = f"Error processing {file_path}: {str(e)}"
                        logger.error(error_msg, exc_info=True)
                        report.errors.append(error_msg)

                # Remove stale documents
                report.documents_removed = await self.remove_stale_documents(session)

        finally:
            self._indexing_in_progress = False

        logger.info(f"Reindex complete: {report}")
        return report

    async def start_background_indexing(self) -> None:
        """Start background indexing task (non-blocking)."""
        if self._indexing_task and not self._indexing_task.done():
            logger.warning("Background indexing already in progress")
            return

        logger.info("Starting background knowledge indexing")
        self._indexing_task = asyncio.create_task(self._background_index())

    async def _background_index(self) -> None:
        """Background indexing coroutine."""
        try:
            report = await self.full_reindex()
            if report.errors:
                logger.warning(
                    f"Background indexing completed with {len(report.errors)} errors"
                )
            else:
                logger.info(f"Background indexing completed successfully: {report}")
        except Exception as e:
            logger.error(f"Background indexing failed: {e}", exc_info=True)

    @property
    def is_indexing(self) -> bool:
        """Check if indexing is currently in progress."""
        return self._indexing_in_progress


# Global singleton
_ingestion_service: Optional[KnowledgeIngestionService] = None


def get_ingestion_service() -> KnowledgeIngestionService:
    """Get the global ingestion service instance."""
    global _ingestion_service
    if _ingestion_service is None:
        _ingestion_service = KnowledgeIngestionService()
    return _ingestion_service


async def startup_knowledge_indexing() -> None:
    """
    Called during app startup to trigger background indexing.

    This is non-blocking - the server starts accepting requests
    while indexing runs in the background.
    """
    if not ENABLE_KNOWLEDGE_SYSTEM:
        logger.info("Knowledge system disabled")
        return

    from ..app_config.environment import KNOWLEDGE_REINDEX_ON_STARTUP

    if not KNOWLEDGE_REINDEX_ON_STARTUP:
        logger.info("Knowledge reindex on startup disabled")
        return

    service = get_ingestion_service()
    await service.start_background_indexing()
