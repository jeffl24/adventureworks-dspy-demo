"""
Fact management API endpoints for the fact system.
Provides CRUD operations for atomic facts and learning queue management.
"""

import logging
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlmodel.ext.asyncio.session import AsyncSession
from sqlmodel import select, func

from ..app_config.environment import ENABLE_FACT_SYSTEM
from ..db.db import AsyncSessionLocal
from ..db.models import AtomicFact, FactLearningQueue
from ..services.embedding_service import get_embedding_service
from ..utilities.jwt import verify_token

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/facts", tags=["facts"], dependencies=[Depends(verify_token)]
)


def check_fact_system_enabled():
    """Dependency to check if fact system is enabled"""
    if not ENABLE_FACT_SYSTEM:
        raise HTTPException(status_code=503, detail="Fact system is disabled")


# Pydantic models for API requests/responses
from pydantic import BaseModel


class FactResponse(BaseModel):
    id: int
    fact_text: str
    source: Optional[str] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class FactCreateRequest(BaseModel):
    fact_text: str
    source: Optional[str] = None


class FactUpdateRequest(BaseModel):
    fact_text: Optional[str] = None
    source: Optional[str] = None
    is_active: Optional[bool] = None


class QueueItemResponse(BaseModel):
    id: int
    fact_text: str
    source_session_id: Optional[str] = None
    source_context: Optional[str] = None
    status: str
    reviewed_by: Optional[str] = None
    review_notes: Optional[str] = None
    created_at: datetime
    reviewed_at: Optional[datetime] = None


class QueueReviewRequest(BaseModel):
    action: str  # "approve", "reject", "edit_and_approve"
    review_notes: Optional[str] = None
    edited_fact_text: Optional[str] = None  # For edit_and_approve action


# Atomic Facts endpoints
@router.get("/", response_model=List[FactResponse])
async def list_facts(
    request: Request,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    search: Optional[str] = Query(None),
    active_only: bool = Query(True),
    _=Depends(check_fact_system_enabled),
):
    """List atomic facts with optional filtering and search"""
    async with AsyncSessionLocal() as session:
        query = select(AtomicFact)

        if active_only:
            query = query.where(AtomicFact.is_active == True)

        if search:
            # Use semantic search if available, otherwise fallback to text search
            try:
                embedding_service = get_embedding_service()
                similar_facts = await embedding_service.find_similar_facts(
                    session=session,
                    query_text=search,
                    limit=limit,
                    threshold=0.5,  # Lower threshold for search
                )
                return [
                    FactResponse(
                        id=fact.id,
                        fact_text=fact.fact_text,
                        source=fact.source,
                        is_active=fact.is_active,
                        created_at=fact.created_at,
                        updated_at=fact.updated_at,
                    )
                    for fact, similarity in similar_facts
                ]
            except Exception as e:
                logger.warning(
                    f"Semantic search failed, falling back to text search: {e}"
                )
                query = query.where(AtomicFact.fact_text.contains(search))

        query = query.offset(skip).limit(limit).order_by(AtomicFact.created_at.desc())

        result = await session.execute(query)
        facts = result.scalars().all()

        return [
            FactResponse(
                id=fact.id,
                fact_text=fact.fact_text,
                source=fact.source,
                is_active=fact.is_active,
                created_at=fact.created_at,
                updated_at=fact.updated_at,
            )
            for fact in facts
        ]


@router.post("/", response_model=FactResponse)
async def create_fact(
    request: Request,
    fact_request: FactCreateRequest,
    _=Depends(check_fact_system_enabled),
):
    """Create a new atomic fact"""
    claims = request.state.claims
    username = claims.get("username", "unknown")

    async with AsyncSessionLocal() as session:
        # Check for exact text duplicates only (case-insensitive, whitespace normalized)
        existing_fact_result = await session.execute(
            select(AtomicFact)
            .where(
                func.lower(func.trim(AtomicFact.fact_text))
                == func.lower(func.trim(fact_request.fact_text))
            )
            .where(AtomicFact.is_active == True)
        )
        existing_fact = existing_fact_result.scalar_one_or_none()

        if existing_fact:
            raise HTTPException(
                status_code=409,
                detail="A fact with identical text already exists",
            )

        # Create new fact with embedding
        embedding_service = get_embedding_service()
        new_fact = await embedding_service.create_fact(
            fact_text=fact_request.fact_text,
            source=fact_request.source or f"Manual entry by {username}",
            is_active=True,
        )

        session.add(new_fact)
        await session.commit()
        await session.refresh(new_fact)

        return FactResponse(
            id=new_fact.id,
            fact_text=new_fact.fact_text,
            source=new_fact.source,
            is_active=new_fact.is_active,
            created_at=new_fact.created_at,
            updated_at=new_fact.updated_at,
        )


@router.get("/{fact_id}", response_model=FactResponse)
async def get_fact(
    request: Request,
    fact_id: int,
    _=Depends(check_fact_system_enabled),
):
    """Get a specific atomic fact by ID"""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(AtomicFact).where(AtomicFact.id == fact_id)
        )
        fact = result.scalar_one_or_none()

        if not fact:
            raise HTTPException(status_code=404, detail="Fact not found")

        return FactResponse(
            id=fact.id,
            fact_text=fact.fact_text,
            source=fact.source,
            is_active=fact.is_active,
            created_at=fact.created_at,
            updated_at=fact.updated_at,
        )


@router.put("/{fact_id}", response_model=FactResponse)
async def update_fact(
    request: Request,
    fact_id: int,
    fact_update: FactUpdateRequest,
    _=Depends(check_fact_system_enabled),
):
    """Update an atomic fact"""
    claims = request.state.claims
    username = claims.get("username", "unknown")

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(AtomicFact).where(AtomicFact.id == fact_id)
        )
        fact = result.scalar_one_or_none()

        if not fact:
            raise HTTPException(status_code=404, detail="Fact not found")

        # Update fields if provided
        update_embedding = False
        if fact_update.fact_text is not None:
            fact.fact_text = fact_update.fact_text
            update_embedding = True

            # If this was a learned fact and the text is being changed, mark it as edited
            if (
                fact.source
                and "Learning queue" in fact.source
                and "post-edited" not in fact.source
            ):
                fact.source = fact.source.replace(")", f", post-edited by {username})")

        if fact_update.source is not None:
            fact.source = fact_update.source
        if fact_update.is_active is not None:
            fact.is_active = fact_update.is_active

        # Update embedding if fact text changed
        if update_embedding:
            embedding_service = get_embedding_service()
            await embedding_service.update_fact_embedding(session, fact)
        else:
            session.add(fact)
            await session.commit()
            await session.refresh(fact)

        return FactResponse(
            id=fact.id,
            fact_text=fact.fact_text,
            source=fact.source,
            is_active=fact.is_active,
            created_at=fact.created_at,
            updated_at=fact.updated_at,
        )


@router.delete("/{fact_id}", status_code=204)
async def delete_fact(
    request: Request,
    fact_id: int,
    _=Depends(check_fact_system_enabled),
):
    """Delete an atomic fact (soft delete by setting is_active=False)"""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(AtomicFact).where(AtomicFact.id == fact_id)
        )
        fact = result.scalar_one_or_none()

        if not fact:
            raise HTTPException(status_code=404, detail="Fact not found")

        fact.is_active = False
        session.add(fact)
        await session.commit()

        return Response(status_code=204)


# Learning Queue endpoints
@router.get("/queue/", response_model=List[QueueItemResponse])
async def list_queue_items(
    request: Request,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    status: Optional[str] = Query(None),
    _=Depends(check_fact_system_enabled),
):
    """List learning queue items"""
    async with AsyncSessionLocal() as session:
        query = select(FactLearningQueue)

        if status:
            query = query.where(FactLearningQueue.status == status)

        query = (
            query.offset(skip)
            .limit(limit)
            .order_by(FactLearningQueue.created_at.desc())
        )

        result = await session.execute(query)
        queue_items = result.scalars().all()

        return [
            QueueItemResponse(
                id=item.id,
                fact_text=item.fact_text,
                source_session_id=item.source_session_id,
                source_context=item.source_context,
                status=item.status,
                reviewed_by=item.reviewed_by,
                review_notes=item.review_notes,
                created_at=item.created_at,
                reviewed_at=item.reviewed_at,
            )
            for item in queue_items
        ]


@router.post("/queue/{queue_id}/review")
async def review_queue_item(
    request: Request,
    queue_id: int,
    review_request: QueueReviewRequest,
    _=Depends(check_fact_system_enabled),
):
    """Review a learning queue item (approve, reject, or edit and approve)"""
    claims = request.state.claims
    username = claims.get("username", "unknown")

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(FactLearningQueue).where(FactLearningQueue.id == queue_id)
        )
        queue_item = result.scalar_one_or_none()

        if not queue_item:
            raise HTTPException(status_code=404, detail="Queue item not found")

        if queue_item.status != "pending":
            raise HTTPException(status_code=400, detail="Queue item already reviewed")

        embedding_service = get_embedding_service()

        if review_request.action == "approve":
            # Create new atomic fact with embedding
            new_fact = await embedding_service.create_fact(
                fact_text=queue_item.fact_text,
                source=f"Learning queue (session: {queue_item.source_session_id})",
                is_active=True,
            )
            session.add(new_fact)
            await session.commit()
            await session.refresh(new_fact)

            # Update queue item status
            queue_item.status = "approved"
            queue_item.reviewed_by = username
            queue_item.review_notes = review_request.review_notes
            queue_item.reviewed_at = datetime.utcnow()

        elif review_request.action == "edit_and_approve":
            if not review_request.edited_fact_text:
                raise HTTPException(
                    status_code=400,
                    detail="edited_fact_text required for edit_and_approve action",
                )

            # Create new atomic fact with edited text and embedding
            new_fact = await embedding_service.create_fact(
                fact_text=review_request.edited_fact_text,
                source=f"Learning queue (edited, session: {queue_item.source_session_id})",
                is_active=True,
            )
            session.add(new_fact)
            await session.commit()
            await session.refresh(new_fact)

            # Update queue item status
            queue_item.status = "approved"
            queue_item.reviewed_by = username
            queue_item.review_notes = (
                review_request.review_notes or f"Edited from: {queue_item.fact_text}"
            )
            queue_item.reviewed_at = datetime.utcnow()

        elif review_request.action == "reject":
            queue_item.status = "rejected"
            queue_item.reviewed_by = username
            queue_item.review_notes = review_request.review_notes
            queue_item.reviewed_at = datetime.utcnow()

        else:
            raise HTTPException(
                status_code=400,
                detail="Invalid action. Must be 'approve', 'reject', or 'edit_and_approve'",
            )

        session.add(queue_item)
        await session.commit()
        await session.refresh(queue_item)

        return QueueItemResponse(
            id=queue_item.id,
            fact_text=queue_item.fact_text,
            source_session_id=queue_item.source_session_id,
            source_context=queue_item.source_context,
            status=queue_item.status,
            reviewed_by=queue_item.reviewed_by,
            review_notes=queue_item.review_notes,
            created_at=queue_item.created_at,
            reviewed_at=queue_item.reviewed_at,
        )


@router.delete("/queue/{queue_id}", status_code=204)
async def delete_queue_item(
    request: Request,
    queue_id: int,
    _=Depends(check_fact_system_enabled),
):
    """Delete a learning queue item"""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(FactLearningQueue).where(FactLearningQueue.id == queue_id)
        )
        queue_item = result.scalar_one_or_none()

        if not queue_item:
            raise HTTPException(status_code=404, detail="Queue item not found")

        await session.delete(queue_item)
        await session.commit()

        return Response(status_code=204)
