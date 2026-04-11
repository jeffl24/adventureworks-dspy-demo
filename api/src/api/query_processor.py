import datetime
import logging
import json
from typing import Iterator, AsyncIterator, Dict, Any, Optional

from fastapi import HTTPException, BackgroundTasks
from sqlmodel.ext.asyncio.session import AsyncSession
from sse_starlette import EventSourceResponse

from src.agents.planner.planner import Planner
from src.api.request_models import StreamingRequestModel, StreamingPayload
from src.db import get_token_usage_for_month
from src.db.models import User
from src.db.user_session.chat_history import get_chat_message_history
from src.db.user_session.model import PlanningSession
from src.db.utils import get_or_create_user
from src.utilities.tracing import set_trace_tags
from src.utilities.streaming import (
    save_session_history,
    conclude_stream,
    collect_token_usage,
    agent_stream,
)
from src.utilities.request_token_tracker import create_request_token_tracker

logger = logging.getLogger(__name__)


async def validate_user_token_quota(user: User, db_session: AsyncSession) -> int:
    """JWT protected planner stream. Enforces user quotas."""
    now = datetime.datetime.now()

    logger.debug(f"User {user.username} quota: {user.role.token_quota}")

    # get user's token usage for the current month
    token_usage = await get_token_usage_for_month(db_session, user, now.month, now.year)
    logger.debug(f"{user.username} token usage month to date: {token_usage.usage}")

    # check to see if user used their quota
    # Note: a quota of -1 indicates unlimited, so we don't need to check their usage for the month
    # Note: this is a soft quota, as long as their usage for the month is below we will let them execute the query
    if user.role.token_quota != -1 and token_usage.usage >= token_usage.token_quota:
        logger.info(
            f"User {user.username} has exceeded quota. Monthly usage: {token_usage.usage}. "
            f"Monthly quota: {token_usage.token_quota}"
        )
        # raise a 403 forbidden
        raise HTTPException(status_code=403, detail="Monthly token quota exceeded")

    return token_usage.usage


async def get_chat_history_for_context(session_id: str, db_session: AsyncSession) -> str:
    """Get chat history formatted for planner context"""
    if not session_id:
        return ""

    try:
        limited_history_manager = await get_chat_message_history(session_id, db_session)
        chat_history = await limited_history_manager.get_messages()
    except Exception as e:
        logger.error(f"Error getting chat history: {e}")
        return ""
    
    if not chat_history:
        return ""

    # Format last 10 messages for context
    last_n = 10
    chat_history_text = [m.content for m in chat_history[-last_n:]]
    return "\n".join(chat_history_text)


async def plan_and_execute_query(
    username: str,
    user_access: dict,
    payload: StreamingRequestModel,
    db_session: AsyncSession,
    background_tasks: BackgroundTasks,
) -> EventSourceResponse:
    """Plans and executes multi-turn agent orchestration for user queries"""

    #NOTE: remove after adding user access to data sources
    print(f"user_access: {user_access}")

    user_input_str = str(payload.input.get("input", ""))
    session_id = str(payload.config.configurable.get("session_id", ""))

    # Get chat history for planner context
    chat_history = await get_chat_history_for_context(session_id, db_session)

    # get the user from the database to check their quota, will create user if they don't exist
    user = await get_or_create_user(db_session, username)
    token_usage = await validate_user_token_quota(user, db_session)

    logger.info("Starting multi-turn planning and execution...")

    # Extract request configuration from payload
    request_config = payload.config.configurable or {}

    # Create planner with context and background tasks passed via constructor
    planner = Planner(
        session_id=session_id,
        chat_history=chat_history,
        background_tasks=background_tasks,
        request_config=request_config,
    )

    # Create StreamingPayload for agent_stream
    streaming_payload = StreamingPayload(
        user_input=payload.input,
        original_user_input=user_input_str,
        reformulated_user_input=user_input_str,
        config=payload.config,
        user=user,
        session_id=session_id,
        current_token_usage=token_usage,
    )

    # Use standard agent_stream infrastructure
    return EventSourceResponse(
        agent_stream(streaming_payload, db_session, planner, chat_history=chat_history)
    )


def stream_canned_response(message: str) -> Iterator[dict]:
    """
    This is a special type of canned response that works without calling an LLM.
    """
    yield {
        "data": json.dumps({"answer": message, "context": []}),
        "event": "data",
    }

    final_event = "end"
    final_message_data = {}

    yield {"event": final_event, "data": json.dumps(final_message_data)}
