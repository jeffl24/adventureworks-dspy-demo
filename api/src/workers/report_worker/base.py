"""
Base report worker system for background processing of report generation jobs.

This module provides the core infrastructure for processing ReportJob records
in the background, with progress tracking and error handling.
"""

import logging
import asyncio
import os
import tempfile
import json
from datetime import datetime
from typing import Optional, Dict, Any, Callable
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.db import AsyncSessionLocal
from src.db.models import ReportJob, User, ReportJobStatus
from src.services.s3_service import S3Service
from src.report.report import generate_complete_report
from src.api.report_endpoints import broadcast_job_update
from src.app_config.environment import TIMESCALE_CONNECTION_STRING


logger = logging.getLogger(__name__)


class ReportWorker:
    """Background worker for processing report generation jobs."""

    def __init__(
        self,
        db_url: str,
        s3_service: S3Service,
        polling_interval: int = 1,
    ):
        self.db_url = db_url  # App DB for job management
        self.s3_service = s3_service
        self.polling_interval = polling_interval
        self.running = False

        self.timescale_db_url: str = TIMESCALE_CONNECTION_STRING

        # Initialize ThreadPoolExecutor with single thread to maintain sequential processing
        self.executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="report-worker"
        )

    async def start(self):
        """Start the worker loop."""
        logger.info("Starting report worker")
        self.running = True

        # Perform startup recovery
        await self._recovery_on_startup()

        # Start main processing loop
        while self.running:
            try:
                await self._process_queue()
                await asyncio.sleep(self.polling_interval)
            except Exception as e:
                logger.error(f"Error in worker loop: {e}")
                await asyncio.sleep(self.polling_interval)

    async def stop(self):
        """Stop the worker."""
        logger.info("Stopping report worker")
        self.running = False

        # Shutdown the thread pool executor
        self.executor.shutdown(wait=True)
        logger.info("Thread pool executor shutdown complete")

    async def _recovery_on_startup(self):
        """Cancel any jobs that were processing when the application shut down."""
        logger.info("Running startup recovery")

        async with AsyncSessionLocal() as session:
            # Find all jobs with status="processing"
            stmt = select(ReportJob).where(
                ReportJob.status == ReportJobStatus.PROCESSING
            )
            result = await session.exec(stmt)
            processing_jobs = result.all()

            if processing_jobs:
                logger.info(
                    f"Found {len(processing_jobs)} jobs to cancel during recovery"
                )

                for job in processing_jobs:
                    job.status = ReportJobStatus.CANCELLED
                    job.error_message = "Job cancelled due to application restart"
                    job.completed_at = datetime.utcnow()
                    session.add(job)

                await session.commit()
                logger.info(f"Cancelled {len(processing_jobs)} jobs during recovery")
            else:
                logger.info("No jobs to recover")

    async def _process_queue(self):
        """Process the next job in the queue."""
        async with AsyncSessionLocal() as session:
            # Get the oldest queued job
            stmt = (
                select(ReportJob)
                .where(ReportJob.status == ReportJobStatus.QUEUED)
                .order_by(ReportJob.created_at)
                .limit(1)
            )
            result = await session.exec(stmt)
            job = result.first()

            if job:
                logger.info(f"Processing job {job.id} for user {job.user_id}")
                await self._process_job(job, session)

    async def _process_job(self, job: ReportJob, session: AsyncSession):
        """Process a single report job."""
        try:
            # Mark job as processing
            job.status = ReportJobStatus.PROCESSING
            job.started_at = datetime.utcnow()
            job.progress_percent = 0
            session.add(job)
            await session.commit()

            # Broadcast job status change to connected clients
            broadcast_job_update(job.user_id, job)

            # Load user information
            user_stmt = select(User).where(User.id == job.user_id)
            user_result = await session.exec(user_stmt)
            user = user_result.first()

            if not user:
                raise ValueError(f"User {job.user_id} not found")

            # Get event loop reference for the callback
            loop = asyncio.get_event_loop()

            # Create progress callback that properly updates database and broadcasts
            def progress_callback(progress: int):
                """Progress callback that schedules async database update."""
                try:
                    # Schedule the async update on the main event loop
                    asyncio.run_coroutine_threadsafe(
                        self._update_progress_async(job.id, progress), loop
                    )
                except Exception as e:
                    logger.error(f"Progress update failed: {e}")

            # Generate complete report with enhanced progress tracking
            pdf_content = await loop.run_in_executor(
                self.executor,
                self._generate_report_sync,
                job.config_used,
                job.month,
                progress_callback,
            )

            # Upload to S3 - this completes the job at 100%
            s3_key = await self._upload_to_s3(pdf_content, job)

            # Complete job (100%)
            job.status = ReportJobStatus.COMPLETED
            job.progress_percent = 100
            job.s3_key = s3_key
            job.completed_at = datetime.utcnow()
            session.add(job)
            await session.commit()

            # Broadcast job completion to connected clients
            broadcast_job_update(job.user_id, job)

            logger.info(f"Successfully completed job {job.id}")

        except Exception as e:
            logger.error(f"Job {job.id} failed: {e}")

            # Mark job as failed
            job.status = ReportJobStatus.FAILED
            job.error_message = str(e)
            job.completed_at = datetime.utcnow()
            session.add(job)
            await session.commit()

            # Broadcast job failure to connected clients
            broadcast_job_update(job.user_id, job)

    async def _update_progress_async(self, job_id: int, progress: int):
        """Thread-safe progress update that can be called from executor threads."""
        try:
            async with AsyncSessionLocal() as session:
                # Get the job
                stmt = select(ReportJob).where(ReportJob.id == job_id)
                result = await session.exec(stmt)
                job = result.first()

                if job and progress > job.progress_percent:
                    job.progress_percent = progress
                    session.add(job)
                    await session.commit()

                    # Broadcast job update to connected clients
                    broadcast_job_update(job.user_id, job)

                    logger.debug(f"Job {job_id} progress: {progress}%")
        except Exception as e:
            logger.error(f"Failed to update progress for job {job_id}: {e}")

    def _generate_report_sync(
        self,
        config_name: str,
        month: str,
        progress_callback: Optional[Callable[[int], None]] = None,
    ) -> bytes:
        """Generate PDF report using existing report.py system."""
        # Create temporary directory for report generation
        with tempfile.TemporaryDirectory() as temp_dir:
            # Convert month to report_date format (last day of month)
            month_dt = datetime.strptime(month, "%Y-%m")
            from calendar import monthrange

            last_day = monthrange(month_dt.year, month_dt.month)[1]
            report_date = f"{month}-{last_day:02d}"

            from src.app_config.environment import REPORT_CONFIG_PATH, REPORT_MAPPING_CONFIG_PATH

            config_path = REPORT_CONFIG_PATH
            mapping_config_path = REPORT_MAPPING_CONFIG_PATH

            if not os.path.exists(config_path):
                raise ValueError(f"Config file not found: {config_path}")

            if not os.path.exists(mapping_config_path):
                raise ValueError(
                    f"Mapping config file not found: {mapping_config_path}"
                )

            # Use the existing generate_complete_report function with progress callback
            logger.info(
                f"Generating complete report for month {month} using existing report.py system"
            )
            pdf_content = generate_complete_report(
                config_path=config_path,
                report_date=report_date,
                output_dir=temp_dir,
                db_url=self.timescale_db_url,
                mapping_config_path=mapping_config_path,
                batch_size=20,
                progress_callback=progress_callback,
            )

            logger.info(f"Generated PDF report ({len(pdf_content)} bytes)")
            return pdf_content

    async def _upload_to_s3(self, pdf_content: bytes, job: ReportJob) -> str:
        """Upload PDF to S3 and return the S3 key."""
        # Generate S3 key using the service's standardized format
        s3_key = self.s3_service.generate_s3_key(job.user_id, job.month, job.id)

        # Upload to S3
        success = await self.s3_service.upload_pdf(pdf_content, s3_key)

        if not success:
            raise ValueError(f"Failed to upload PDF to S3: {s3_key}")

        logger.info(f"Successfully uploaded {len(pdf_content)} bytes to S3: {s3_key}")
        return s3_key


# Factory function for creating worker
def create_report_worker(db_url: str, **kwargs) -> ReportWorker:
    """Create a ReportWorker instance."""
    return ReportWorker(db_url, **kwargs)
