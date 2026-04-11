"""
Request and response models for report management API endpoints.
"""

from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

from ..db.models import ReportJobStatus


# Request Models
class QueueReportRequest(BaseModel):
    """Request model for queueing a new report."""

    month: str = Field(
        ..., description="Month in YYYY-MM format", pattern=r"^\d{4}-\d{2}$"
    )
    config_used: str = Field(
        default="default", description="Configuration to use for report generation"
    )


class CancelJobRequest(BaseModel):
    """Request model for cancelling a job."""

    reason: Optional[str] = Field(None, description="Optional reason for cancellation")


# Response Models
class ReportJobResponse(BaseModel):
    """Response model for report job information."""

    id: int
    user_id: int
    month: str
    status: ReportJobStatus
    progress_percent: int
    error_message: Optional[str]
    s3_key: Optional[str]
    config_used: str
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]


class QueueReportResponse(BaseModel):
    """Response model for queuing a report."""

    job_id: int
    message: str
    estimated_completion_time: Optional[str] = None


class GetUserJobsResponse(BaseModel):
    """Response model for getting user's jobs."""

    jobs: List[ReportJobResponse]
    total_count: int
    current_page: int
    page_size: int


class JobDetailsResponse(BaseModel):
    """Response model for detailed job information."""

    job: ReportJobResponse
    metadata: Optional[Dict[str, Any]] = None


class AvailableMonthsResponse(BaseModel):
    """Response model for available months."""

    available_months: List[str]
    latest_data_month: str
    message: str


class DownloadReportResponse(BaseModel):
    """Response model for report download (metadata only - actual file is streamed)."""

    filename: str
    size_bytes: Optional[int]
    content_type: str


class CancelJobResponse(BaseModel):
    """Response model for job cancellation."""

    job_id: int
    message: str
    was_cancelled: bool


# Error Response Models
class ReportErrorResponse(BaseModel):
    """Error response for report-related operations."""

    error: str
    details: Optional[str] = None
    error_code: Optional[str] = None


class ValidationErrorResponse(BaseModel):
    """Validation error response."""

    error: str
    validation_errors: List[Dict[str, Any]]


# Status Models
class JobStatusSummary(BaseModel):
    """Summary of job statuses for a user."""

    total_jobs: int
    queued: int
    processing: int
    completed: int
    failed: int
    cancelled: int


class GetJobStatusResponse(BaseModel):
    """Response model for job status summary."""

    summary: JobStatusSummary
    recent_jobs: List[ReportJobResponse]
