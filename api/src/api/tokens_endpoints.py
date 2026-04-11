import datetime
import logging

from fastapi import Depends, HTTPException, Request
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette.exceptions import HTTPException

from src.db import get_async_session, get_token_usage_for_month, get_user
from src.db.models import UserTokenUsage
from src.db.utils import get_or_create_user

logger = logging.getLogger(__name__)


async def get_token_usage_current_user(
    request: Request, session: AsyncSession = Depends(get_async_session)
) -> UserTokenUsage:
    """
    get the token usage for the current month for the current user
    @param request: request, claims from JWT will be in request state
    @param session: async database connection
    @return: UserTokenUsage
    """
    now = datetime.datetime.now()
    username = request.state.claims["username"]

    # get User from database, create one if it doesn't exist
    user = await get_or_create_user(session, username)

    return await get_token_usage_for_month(session, user, now.month, now.year)


async def get_token_usage(
    username: str, session: AsyncSession = Depends(get_async_session)
) -> UserTokenUsage:
    """
    Get token usage for current month
    @param username: username to get usage for
    @param session: database session
    @return: UserTokenUsage with current month's usage for specified user
    """
    logger.info(f"Getting token usage for: {username}")
    now = datetime.datetime.now()

    # get user, DON'T create if user doesn't exist
    user = await get_user(session, username, create=False)

    if not user:
        logger.warning(f"Could not find username: {username}")
        raise HTTPException(status_code=404, detail=f"User: {username} not found")

    return await get_token_usage_for_month(session, user, now.month, now.year)
