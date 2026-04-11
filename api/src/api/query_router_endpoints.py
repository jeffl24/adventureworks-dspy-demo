import json
import logging

from fastapi import Depends, HTTPException, Request, BackgroundTasks
from sqlmodel.ext.asyncio.session import AsyncSession
from sse_starlette import EventSourceResponse

from src.api.request_models import StreamingRequestModel
from src.db import get_async_session
from src.query_routing.query_processor import plan_and_execute_query

logger = logging.getLogger(__name__)


async def route_query_endpoint(
    request: Request,
    payload: StreamingRequestModel,
    background_tasks: BackgroundTasks,
    db_session: AsyncSession = Depends(get_async_session),
) -> EventSourceResponse:
    try:
        username = request.state.claims["username"]
        user_access = json.loads(request.state.claims.get("custom:access", "{}"))
        if not username:
            raise HTTPException(
                status_code=400, detail="Cannot proceed without a username"
            )

        return await plan_and_execute_query(
            username=username,
            user_access=user_access,
            payload=payload,
            db_session=db_session,
            background_tasks=background_tasks
        )
    except Exception as e:
        logger.error(f"Failed at routing query and streaming response: \n{e}")
        raise HTTPException(status_code=500, detail="Internal server error")
