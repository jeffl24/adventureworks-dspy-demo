import logging
from datetime import datetime
from typing import Optional, List, Dict, Any

from fastapi import Depends, HTTPException, Request, Response
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette import status

from src.api.response_models import (
    GetAllUserSessionsResponse,
    SimpleSessionData,
    GetUserSessionResponse,
    DetailedSessionData,
)
from src.db.user_session.model import PlanningSession, PlanningStep

# Handle potential circular import for app
try:
    from fastapi import Request as _  # Dummy import to test
    import sys
    import os

    sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
    from app import app
except ImportError:
    # If circular import, we'll handle this as a missing dependency
    app = None

from src.db import get_async_session
from src.db.user_session.chat_history import get_chat_messages
from src.db.user_session.chat_history_model import ChatHistory
from sqlalchemy import delete
from src.db.user_session.postgres import (
    get_unique_session_ids,
    mark_delete_user_sessions_metadata,
    select_all_user_sessions,
    select_user_session_metadata,
    select_username_for_session_id,
    mark_delete_user_session_metadata,
)

logger = logging.getLogger(__name__)


async def get_all_user_sessions(
    request: Request, db_session: AsyncSession = Depends(get_async_session)
) -> GetAllUserSessionsResponse:

    username = request.state.claims["username"]

    logger.info("Retrieving all chat sessions for " + str(username))
    result_rows = await select_all_user_sessions(username, db_session)

    simple_session_data = [
        SimpleSessionData(
            session_id=row.session_id,
            last_date_updated=row.last_date_updated,
            summary_title=row.summary_title,
        )
        for row in result_rows
    ]

    return GetAllUserSessionsResponse(user_sessions=simple_session_data)


async def get_user_session(
    request: Request,
    session_id: str,
    db_session: AsyncSession = Depends(get_async_session),
) -> GetUserSessionResponse:
    username = request.state.claims["username"]
    await validate_session_belongs_to_user(username, session_id, db_session)

    logger.info("Retrieving chat session for session id " + str(session_id))

    user_session_data = await select_user_session_metadata(
        username, session_id, db_session
    )

    if not user_session_data:
        return GetUserSessionResponse(user_session=[])
    else:
        session_questions_and_answers = await get_chat_messages(session_id, db_session)

        merged = lambda q_and_a_nodes, chat_item_meta_nodes: [
            {**qa, **chat_meta}
            for qa, chat_meta in zip(q_and_a_nodes, chat_item_meta_nodes)
        ]

        detailed_session_data = merged(
            session_questions_and_answers, user_session_data.chat_items_metadata
        )

        return GetUserSessionResponse(
            user_session=[
                DetailedSessionData(
                    question=data.get("question", ""),
                    answer=data.get("answer", ""),
                    question_tokens=data.get("question_tokens", 0),
                    sources=data.get("sources", []),
                    queries=data.get("queries", []),
                    requests=data.get("requests", []),
                    planning_session=PlanningSession.model_validate(data["planning_session"]) if data.get("planning_session") else None
                )
                for data in detailed_session_data
            ]
        )


async def delete_user_session(
    request: Request,
    session_id: str,
    db_session: AsyncSession = Depends(get_async_session),
) -> Response:
    username = request.state.claims["username"]

    await validate_session_belongs_to_user(username, session_id, db_session)

    # Delete from PostgreSQL (both metadata and chat history)
    await mark_delete_user_session_metadata(username, session_id, db_session)
    
    # Delete chat history from PostgreSQL
    await db_session.exec(
        delete(ChatHistory).where(ChatHistory.session_id == session_id)
    )
    await db_session.commit()

    # on successful delete, we return nothing
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def delete_user_sessions(
    request: Request, db_session: AsyncSession = Depends(get_async_session)
) -> Response:
    username = request.state.claims["username"]

    user_session_ids = await get_unique_session_ids(username, db_session)

    await mark_delete_user_sessions_metadata(username, db_session)
    
    # Delete chat history from PostgreSQL
    if user_session_ids:
        await db_session.exec(
            delete(ChatHistory).where(ChatHistory.session_id.in_(list(user_session_ids)))
        )
        await db_session.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def validate_session_belongs_to_user(
    username: str,
    session_id: str,
    db_session: AsyncSession = Depends(get_async_session),
) -> None:
    """
    If we get None back for the username, then the session_id doesn't exist in the database
    if we get a different username back from the database than the parameter,
    then the session doesn't belong to the user, so we return 403
    Otherwise the session both exists and belongs to the user, so we pass.
    """
    other_username = await select_username_for_session_id(session_id, db_session)
    if not other_username:
        logger.info("User session: " + session_id + " does not exist.")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="session_id not found"
        )
    elif username != other_username:
        logger.info(f"User session: {session_id} does not belong to user: {username}.")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
        )
