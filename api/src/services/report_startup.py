"""
Report system startup integration.

This module handles the initialization of report services and background workers
during application startup.
"""

import os
import logging
import asyncio
from typing import Optional

import dspy

from src.services.timescale.metric_service import MetricService
from src.services.s3_service import create_s3_service
from src.workers.report_worker.base import create_report_worker
from src.api.report_endpoints import init_report_services
from src.app_config.environment import (
    APP_DB_CONNECTION_STRING,
    REPORT_S3_BUCKET,
    TIMESCALE_CONNECTION_STRING,
    COMMENTARY_LLM_MODEL_ID,
    ENABLE_DSPY_CACHE,
)

logger = logging.getLogger(__name__)

# Global instances
_metric_service: Optional[MetricService] = None
_s3_service = None
_report_worker = None
_worker_task: Optional[asyncio.Task] = None


async def initialize_report_system():
    """Initialize the report system services and background worker."""
    global _metric_service, _s3_service, _report_worker, _worker_task

    logger.info("Initializing report system...")

    try:

        # Enable caching if configured
        if ENABLE_DSPY_CACHE:
            logger.info("DSPy caching enabled")

        # Initialize MetricService with TimescaleDB connection
        _metric_service = MetricService(TIMESCALE_CONNECTION_STRING)
        logger.info("MetricService initialized with TimescaleDB connection")

        # Initialize S3Service (REPORT_S3_BUCKET=None for local, set for S3)
        _s3_service = create_s3_service(bucket_name=REPORT_S3_BUCKET)
        storage_mode = f"S3 bucket {REPORT_S3_BUCKET}" if REPORT_S3_BUCKET else "local storage"
        logger.info(f"S3Service initialized: {storage_mode}")

        # Initialize report endpoints with services
        init_report_services(_metric_service, _s3_service)

        # Initialize report worker (uses app DB for job management)
        # Note: Worker now uses report.py system which connects to TimescaleDB internally
        _report_worker = create_report_worker(
            db_url=APP_DB_CONNECTION_STRING, s3_service=_s3_service
        )

        # Perform startup recovery (cancel in-progress jobs)
        await _report_worker._recovery_on_startup()

        # Start background worker task
        _worker_task = asyncio.create_task(_report_worker.start())
        logger.info("Report background worker started")

        logger.info("Report system initialization completed successfully")

    except Exception as e:
        logger.error(f"Failed to initialize report system: {e}")
        raise


async def shutdown_report_system():
    """Shutdown the report system gracefully."""
    global _report_worker, _worker_task

    logger.info("Shutting down report system...")

    try:
        # Stop the worker
        if _report_worker:
            await _report_worker.stop()

        # Cancel the worker task
        if _worker_task and not _worker_task.done():
            _worker_task.cancel()
            try:
                await _worker_task
            except asyncio.CancelledError:
                pass

        logger.info("Report system shutdown completed")

    except Exception as e:
        logger.error(f"Error during report system shutdown: {e}")


def get_metric_service() -> Optional[MetricService]:
    """Get the initialized MetricService instance."""
    return _metric_service


def get_s3_service():
    """Get the initialized S3Service instance."""
    return _s3_service


def get_report_worker():
    """Get the initialized ReportWorker instance."""
    return _report_worker
