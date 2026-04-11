import logging

from fastapi import APIRouter, Depends, Request, status
from starlette.responses import StreamingResponse

from src.api.user_session_endpoints import (
    delete_user_session,
    delete_user_sessions,
    get_all_user_sessions,
    get_user_session,
)
from src.db.models import UserTokenUsage
from src.utilities.jwt import verify_token

from .query_router_endpoints import route_query_endpoint
from .response_models import (
    MessageResponse,
    NotAuthorizedResponse,
    NotFoundResponse,
    SignedURL,
    GetAllUserSessionsResponse,
    GetUserSessionResponse,
)
from .signed_url_endpoints import get_signed_url
from .sql_agent_endpoints import sql_agent_stream_endpoint
from .tokens_endpoints import get_token_usage, get_token_usage_current_user
from src.app_config.environment import ENABLE_FACT_SYSTEM

logger = logging.getLogger(__name__)

# Set up the endpoints that require a JWT
# all routes that require a JWT should be added to this APIRouter and will have the /private prefix
protected_routes = APIRouter(prefix="/private", dependencies=[Depends(verify_token)])

# Import and include fact endpoints if fact system is enabled
try:
    if ENABLE_FACT_SYSTEM:
        from .fact_endpoints import router as fact_router

        protected_routes.include_router(fact_router)
        logger.info("Fact system endpoints enabled")
except ImportError:
    logger.warning("Fact system endpoints not available")

# Import report endpoints
from .report_endpoints import (
    queue_report,
    get_user_jobs,
    get_job_details,
    get_available_months,
    download_report,
    cancel_job,
    get_job_status_summary,
    stream_job_updates,
)
from .report_models import (
    QueueReportRequest,
    QueueReportResponse,
    GetUserJobsResponse,
    JobDetailsResponse,
    AvailableMonthsResponse,
    CancelJobResponse,
    GetJobStatusResponse,
    ReportErrorResponse,
)


@protected_routes.get("/check_jwt", response_model=MessageResponse)
async def check_jwt(request: Request) -> dict:
    """
    This is an example of a JWT protected endpoint.
    Shows how the token's claims have been injected into the request state by the verify_token dependency.
    """
    claims = request.state.claims
    return {
        "message": f"JWT is valid. Hello {claims['username']}!",
    }


# Add rag stream route
protected_routes.add_api_route(
    "/rag/stream",
    endpoint=route_query_endpoint,
    methods=["POST"],
    response_class=StreamingResponse,
)

# Add SQL agent stream route
protected_routes.add_api_route(
    "/sql-agent/stream",
    endpoint=sql_agent_stream_endpoint,
    methods=["POST"],
    response_class=StreamingResponse,
)

# add token related routes
protected_routes.add_api_route(
    "/token_usage_current_month",
    endpoint=get_token_usage_current_user,
    methods=["GET"],
    response_model=UserTokenUsage,
)
protected_routes.add_api_route(
    "/token_usage_current_month/{username:str}",
    endpoint=get_token_usage,
    methods=["GET"],
    response_model=UserTokenUsage,
)

# import route for signing URLs
protected_routes.add_api_route(
    "/sign_url/{file_path:path}",
    endpoint=get_signed_url,
    methods=["GET"],
    response_model=SignedURL,
)

# user session routes
protected_routes.add_api_route(
    "/user_sessions",
    endpoint=get_all_user_sessions,
    methods=["GET"],
    response_model=GetAllUserSessionsResponse,
)

protected_routes.add_api_route(
    "/user_sessions",
    endpoint=delete_user_sessions,
    methods=["DELETE"],
    status_code=status.HTTP_204_NO_CONTENT,
)

protected_routes.add_api_route(
    "/user_sessions/{session_id:str}",
    endpoint=get_user_session,
    methods=["GET"],
    response_model=GetUserSessionResponse,
)

protected_routes.add_api_route(
    "/user_sessions/{session_id:str}",
    endpoint=delete_user_session,
    methods=["DELETE"],
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        403: {"model": NotAuthorizedResponse},
        404: {"model": NotFoundResponse},
    },
)


# Report management routes
protected_routes.add_api_route(
    "/reports/queue",
    endpoint=queue_report,
    methods=["POST"],
    response_model=QueueReportResponse,
    responses={
        400: {"model": ReportErrorResponse},
        409: {"model": ReportErrorResponse},
        500: {"model": ReportErrorResponse},
    },
)

protected_routes.add_api_route(
    "/reports/jobs",
    endpoint=get_user_jobs,
    methods=["GET"],
    response_model=GetUserJobsResponse,
)

protected_routes.add_api_route(
    "/reports/jobs/{job_id:int}",
    endpoint=get_job_details,
    methods=["GET"],
    response_model=JobDetailsResponse,
    responses={
        404: {"model": ReportErrorResponse},
    },
)

protected_routes.add_api_route(
    "/reports/available-months",
    endpoint=get_available_months,
    methods=["GET"],
    response_model=AvailableMonthsResponse,
    responses={
        500: {"model": ReportErrorResponse},
    },
)

protected_routes.add_api_route(
    "/reports/jobs/{job_id:int}/download",
    endpoint=download_report,
    methods=["GET"],
    response_class=StreamingResponse,
    responses={
        404: {"model": ReportErrorResponse},
        500: {"model": ReportErrorResponse},
    },
)

protected_routes.add_api_route(
    "/reports/jobs/{job_id:int}/cancel",
    endpoint=cancel_job,
    methods=["DELETE"],
    response_model=CancelJobResponse,
    responses={
        400: {"model": ReportErrorResponse},
        404: {"model": ReportErrorResponse},
    },
)

protected_routes.add_api_route(
    "/reports/status-summary",
    endpoint=get_job_status_summary,
    methods=["GET"],
    response_model=GetJobStatusResponse,
)

# SSE endpoint for real-time job updates
protected_routes.add_api_route(
    "/reports/jobs/stream",
    endpoint=stream_job_updates,
    methods=["GET"],
)
