"""
API endpoints for report management.

This module provides REST endpoints for queuing, monitoring, and downloading reports.
"""

import logging
import json
import asyncio
from datetime import datetime
from typing import Optional, Dict, Set
import io

from fastapi import HTTPException, Request, Query, Depends
from starlette.responses import StreamingResponse
from sse_starlette import EventSourceResponse
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.db import AsyncSessionLocal
from src.db.models import ReportJob, User, ReportJobStatus
from src.db.utils import get_or_create_user
from src.services.timescale.metric_service import MetricService
from src.services.s3_service import S3Service
from src.utilities.jwt import verify_token

from .report_models import (
    QueueReportRequest,
    QueueReportResponse,
    GetUserJobsResponse,
    JobDetailsResponse,
    AvailableMonthsResponse,
    DownloadReportResponse,
    CancelJobResponse,
    ReportJobResponse,
    JobStatusSummary,
    GetJobStatusResponse,
    ReportErrorResponse,
)

logger = logging.getLogger(__name__)

# These will be injected by the application at startup
metric_service: Optional[MetricService] = None
s3_service: Optional[S3Service] = None


def init_report_services(metric_svc: MetricService, s3_svc: S3Service):
    """Initialize report services (called at application startup)."""
    global metric_service, s3_service
    metric_service = metric_svc
    s3_service = s3_svc
    logger.info("Report services initialized")


async def queue_report(
    request: Request, report_request: QueueReportRequest
) -> QueueReportResponse:
    """Queue a new report for generation."""
    if not metric_service:
        raise HTTPException(status_code=500, detail="Report services not initialized")

    username = request.state.claims["username"]

    # Validate month availability
    if not metric_service.is_month_available(report_request.month):
        raise HTTPException(
            status_code=400,
            detail=f"Month {report_request.month} is not available for reporting",
        )

    # Check if user already has a job for this month
    async with AsyncSessionLocal() as session:
        # Get or create user
        user = await get_or_create_user(session, username)

        existing_job_stmt = select(ReportJob).where(
            ReportJob.user_id == user.id,
            ReportJob.month == report_request.month,
            ReportJob.status.in_([ReportJobStatus.QUEUED, ReportJobStatus.PROCESSING]),
        )
        result = await session.exec(existing_job_stmt)
        existing_job = result.first()

        if existing_job:
            raise HTTPException(
                status_code=409,
                detail=f"You already have a report job for {report_request.month} that is {existing_job.status}",
            )

        # Create new job
        new_job = ReportJob(
            user_id=user.id,
            month=report_request.month,
            config_used=report_request.config_used,
            status=ReportJobStatus.QUEUED,
            progress_percent=0,
            created_at=datetime.utcnow(),
        )

        session.add(new_job)
        await session.commit()
        await session.refresh(new_job)

        logger.info(
            f"Queued report job {new_job.id} for user {user.id}, month {report_request.month}"
        )

        return QueueReportResponse(
            job_id=new_job.id,
            message=f"Report queued successfully for {report_request.month}",
            estimated_completion_time="5-10 minutes",
        )


async def get_user_jobs(
    request: Request,
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(50, ge=1, le=100, description="Number of records to return"),
    status: Optional[str] = Query(None, description="Filter by status"),
) -> GetUserJobsResponse:
    """Get user's report jobs with pagination."""
    username = request.state.claims["username"]

    async with AsyncSessionLocal() as session:
        # Get or create user
        user = await get_or_create_user(session, username)

        # Build query
        query = select(ReportJob).where(ReportJob.user_id == user.id)

        if status:
            query = query.where(ReportJob.status == status)

        # Get total count
        count_result = await session.exec(query)
        total_count = len(count_result.all())

        # Get paginated results
        paginated_query = (
            query.order_by(ReportJob.created_at.desc()).offset(skip).limit(limit)
        )
        result = await session.exec(paginated_query)
        jobs = result.all()

        job_responses = [
            ReportJobResponse(
                id=job.id,
                user_id=job.user_id,
                month=job.month,
                status=job.status,
                progress_percent=job.progress_percent,
                error_message=job.error_message,
                s3_key=job.s3_key,
                config_used=job.config_used,
                created_at=job.created_at,
                started_at=job.started_at,
                completed_at=job.completed_at,
            )
            for job in jobs
        ]

        return GetUserJobsResponse(
            jobs=job_responses,
            total_count=total_count,
            current_page=skip // limit + 1,
            page_size=limit,
        )


async def get_job_details(request: Request, job_id: int) -> JobDetailsResponse:
    """Get detailed information about a specific job."""
    username = request.state.claims["username"]

    async with AsyncSessionLocal() as session:
        # Get or create user
        user = await get_or_create_user(session, username)

        stmt = select(ReportJob).where(
            ReportJob.id == job_id, ReportJob.user_id == user.id
        )
        result = await session.exec(stmt)
        job = result.first()

        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

        job_response = ReportJobResponse(
            id=job.id,
            user_id=job.user_id,
            month=job.month,
            status=job.status,
            progress_percent=job.progress_percent,
            error_message=job.error_message,
            s3_key=job.s3_key,
            config_used=job.config_used,
            created_at=job.created_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
        )

        # Add metadata for completed jobs
        metadata = None
        if job.status == ReportJobStatus.COMPLETED and job.s3_key and s3_service:
            s3_metadata = await s3_service.get_pdf_metadata(job.s3_key)
            if s3_metadata:
                metadata = {
                    "file_size": s3_metadata.get("size", 0),
                    "last_modified": s3_metadata.get("last_modified"),
                    "content_type": s3_metadata.get("content_type"),
                }

        return JobDetailsResponse(job=job_response, metadata=metadata)


async def get_available_months(request: Request) -> AvailableMonthsResponse:
    """Get months available for report generation."""
    if not metric_service:
        raise HTTPException(status_code=500, detail="Report services not initialized")

    try:
        available_months = metric_service.get_available_months()
        latest_data_month = metric_service.get_latest_data_month()

        message = f"Found {len(available_months)} months available for reporting"
        if latest_data_month:
            message += f". Latest data: {latest_data_month}"

        return AvailableMonthsResponse(
            available_months=available_months,
            latest_data_month=latest_data_month,
            message=message,
        )

    except Exception as e:
        logger.error(f"Error getting available months: {e}")
        raise HTTPException(status_code=500, detail="Failed to get available months")


async def download_report(request: Request, job_id: int) -> StreamingResponse:
    """Download a completed report PDF with authentication."""
    if not s3_service:
        raise HTTPException(status_code=500, detail="S3 service not initialized")

    username = request.state.claims["username"]

    async with AsyncSessionLocal() as session:
        # Get or create user
        user = await get_or_create_user(session, username)

        # Verify job belongs to user and is completed
        stmt = select(ReportJob).where(
            ReportJob.id == job_id,
            ReportJob.user_id == user.id,
            ReportJob.status == ReportJobStatus.COMPLETED,
        )
        result = await session.exec(stmt)
        job = result.first()

        if not job:
            raise HTTPException(status_code=404, detail="Completed report not found")

        if not job.s3_key:
            raise HTTPException(
                status_code=500, detail="Report file location not found"
            )

        # Get PDF stream from S3
        pdf_stream = await s3_service.get_pdf_stream(job.s3_key)

        if not pdf_stream:
            raise HTTPException(
                status_code=404, detail="Report file not found in storage"
            )

        # Generate filename
        filename = f"report-{job.month}-{job_id}.pdf"

        logger.info(f"Serving report download for job {job_id} to user {user.id}")

        return StreamingResponse(
            io.BytesIO(pdf_stream.getvalue()),
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )


async def cancel_job(request: Request, job_id: int) -> CancelJobResponse:
    """Cancel a queued job (only possible if not started)."""
    username = request.state.claims["username"]

    async with AsyncSessionLocal() as session:
        # Get or create user
        user = await get_or_create_user(session, username)

        # Find the job
        stmt = select(ReportJob).where(
            ReportJob.id == job_id, ReportJob.user_id == user.id
        )
        result = await session.exec(stmt)
        job = result.first()

        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

        # Can only cancel queued jobs
        if job.status != ReportJobStatus.QUEUED:
            raise HTTPException(
                status_code=400, detail=f"Cannot cancel job with status: {job.status}"
            )

        # Cancel the job
        job.status = ReportJobStatus.CANCELLED
        job.error_message = "Cancelled by user"
        job.completed_at = datetime.utcnow()
        session.add(job)
        await session.commit()

        logger.info(f"User {user.id} cancelled job {job_id}")

        return CancelJobResponse(
            job_id=job_id, message="Job cancelled successfully", was_cancelled=True
        )


async def get_job_status_summary(request: Request) -> GetJobStatusResponse:
    """Get summary of user's job statuses."""
    username = request.state.claims["username"]

    async with AsyncSessionLocal() as session:
        # Get or create user
        user = await get_or_create_user(session, username)

        # Get all jobs for user
        stmt = select(ReportJob).where(ReportJob.user_id == user.id)
        result = await session.exec(stmt)
        all_jobs = result.all()

        # Calculate summary
        summary = JobStatusSummary(
            total_jobs=len(all_jobs),
            queued=len([j for j in all_jobs if j.status == ReportJobStatus.QUEUED]),
            processing=len(
                [j for j in all_jobs if j.status == ReportJobStatus.PROCESSING]
            ),
            completed=len(
                [j for j in all_jobs if j.status == ReportJobStatus.COMPLETED]
            ),
            failed=len([j for j in all_jobs if j.status == ReportJobStatus.FAILED]),
            cancelled=len(
                [j for j in all_jobs if j.status == ReportJobStatus.CANCELLED]
            ),
        )

        # Get recent jobs (last 10)
        recent_stmt = (
            select(ReportJob)
            .where(ReportJob.user_id == user.id)
            .order_by(ReportJob.created_at.desc())
            .limit(10)
        )
        recent_result = await session.exec(recent_stmt)
        recent_jobs = recent_result.all()

        recent_job_responses = [
            ReportJobResponse(
                id=job.id,
                user_id=job.user_id,
                month=job.month,
                status=job.status,
                progress_percent=job.progress_percent,
                error_message=job.error_message,
                s3_key=job.s3_key,
                config_used=job.config_used,
                created_at=job.created_at,
                started_at=job.started_at,
                completed_at=job.completed_at,
            )
            for job in recent_jobs
        ]

        return GetJobStatusResponse(summary=summary, recent_jobs=recent_job_responses)


# Simple in-memory event system for SSE
class JobEventBroadcaster:
    """Simple event broadcaster for job updates."""

    def __init__(self):
        self.subscribers: Dict[int, Set[asyncio.Queue]] = {}  # user_id -> set of queues

    def subscribe(self, user_id: int) -> asyncio.Queue:
        """Subscribe to job updates for a user."""
        if user_id not in self.subscribers:
            self.subscribers[user_id] = set()

        queue = asyncio.Queue()
        self.subscribers[user_id].add(queue)
        return queue

    def unsubscribe(self, user_id: int, queue: asyncio.Queue):
        """Unsubscribe from job updates."""
        if user_id in self.subscribers:
            self.subscribers[user_id].discard(queue)
            if not self.subscribers[user_id]:
                del self.subscribers[user_id]

    async def broadcast_job_update(self, user_id: int, job_data: dict):
        """Broadcast a job update to all subscribers for a user."""
        if user_id not in self.subscribers:
            return

        # Remove closed queues and broadcast to active ones
        active_queues = set()
        for queue in list(self.subscribers[user_id]):
            try:
                queue.put_nowait(job_data)
                active_queues.add(queue)
            except:
                # Queue is closed or full, ignore
                pass

        self.subscribers[user_id] = active_queues
        if not active_queues:
            del self.subscribers[user_id]


# Global broadcaster instance
job_broadcaster = JobEventBroadcaster()


async def stream_job_updates(request: Request) -> EventSourceResponse:
    """SSE endpoint for streaming job updates to authenticated users."""
    username = request.state.claims["username"]

    async with AsyncSessionLocal() as session:
        # Get or create user
        user = await get_or_create_user(session, username)
        user_id = user.id

    logger.info(f"Starting SSE stream for user {user_id}")

    async def event_generator():
        queue = job_broadcaster.subscribe(user_id)
        try:
            while True:
                try:
                    # Wait for job update with timeout for keepalive
                    job_data = await asyncio.wait_for(queue.get(), timeout=30.0)

                    # Format as proper SSE event
                    yield {
                        "data": json.dumps(job_data),
                        "event": "data",
                    }

                except asyncio.TimeoutError:
                    # Send keepalive
                    yield {
                        "data": json.dumps({"type": "keepalive"}),
                        "event": "keepalive",
                    }

                except asyncio.CancelledError:
                    break

        except Exception as e:
            logger.error(f"Error in SSE stream for user {user_id}: {e}")
        finally:
            job_broadcaster.unsubscribe(user_id, queue)
            logger.info(f"Closed SSE stream for user {user_id}")

    return EventSourceResponse(event_generator())


def broadcast_job_update(user_id: int, job: ReportJob):
    """Helper function to broadcast job updates (called from worker)."""
    job_data = {
        "type": "job_update",
        "job": {
            "id": job.id,
            "user_id": job.user_id,
            "month": job.month,
            "status": job.status,
            "progress_percent": job.progress_percent,
            "error_message": job.error_message,
            "config_used": job.config_used,
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        },
    }

    # Use asyncio.create_task to avoid blocking
    try:
        loop = asyncio.get_event_loop()
        loop.create_task(job_broadcaster.broadcast_job_update(user_id, job_data))
    except RuntimeError:
        # No event loop running, skip broadcasting
        pass
