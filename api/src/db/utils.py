"""some helper functions related to interacting with the database"""

import datetime
import logging

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError, NoResultFound
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.app_config.environment import DEFAULT_USER_ROLE

from .models import Role, TokenUsage, User, UserTokenUsage, create_user_if_not_exists

logger = logging.getLogger(__name__)


async def get_user(
    session: AsyncSession, username: str, create: bool = False
) -> User | None:
    """
    get a user from the database for a specified ID, optionally create the user if it does not exist
    @param session: async database session
    @param username: username of User to get
    @param create: if true, create the user if they do not already exist
    @return: User if found or created, otherwise returns None
    """
    result = await session.exec(select(User).where(User.username == username))
    try:
        if create:
            # will raise a not found result if they don't exist, which we will handle by attempting to create User
            user = result.one()
        else:
            # create is false, so we want to return None if User does not exist
            user = result.one_or_none()
    except NoResultFound:
        # user not in database, try to create
        user = await __create_user(session, username)

        # we weren't able to find a username and for some reason we couldn't create the user
        # we'll end up returning None and let the caller handle it
        if user is None:
            logger.error("Unable to create user.")

    return user


async def get_token_usage_for_month(
    session: AsyncSession, user: User, month: int, year: int
) -> UserTokenUsage:
    """
    Get the token usage by a User for a specified month and year
    @param session: async database session
    @param user: User for which to get usage
    @param month: integer month
    @param year: integer year
    @return: returns User's usage for the specified month and year
    """

    # get the user's token usage for specified month/year
    token_usage = await __get_token_usage(session, user, month, year)
    if token_usage:
        # found a record for the user for this month
        user_token_usage = UserTokenUsage(
            username=user.username,
            token_quota=user.role.token_quota,
            usage=token_usage.usage,
            prompt_token_usage=token_usage.prompt_token_usage,
            output_token_usage=token_usage.output_token_usage,
            month=token_usage.month,
            year=token_usage.year,
            interactions=token_usage.interactions,
        )
    else:
        # user doesn't have any usage for the month/year, return zero usage
        now = datetime.datetime.now()
        user_token_usage = UserTokenUsage(
            username=user.username,
            token_quota=user.role.token_quota,
            usage=0,
            prompt_token_usage=0,
            output_token_usage=0,
            month=now.month,
            year=now.year,
            interactions=0,
        )
    return user_token_usage


async def add_token_usage(
    session: AsyncSession,
    user: User,
    tokens: int,
    input_tokens: int,
    output_tokens: int,
) -> int:
    """
    Add a user's token usage to the database.
    @param session: async database session
    @param user: User the usage belongs to
    @param tokens: Number of tokens to add to usage
    @param input_tokens: Number of tokens that were input
    @param output_tokens: Number of tokens that were output
    @return: new usage value
    """
    now = datetime.datetime.now()

    token_usage = await __get_token_usage(session, user, now.month, now.year)

    if not token_usage:
        # user doesn't have any usage for the month, create a new record
        token_usage = TokenUsage(
            usage=tokens,
            prompt_token_usage=input_tokens,
            output_token_usage=output_tokens,
            user_id=user.id,
            month=now.month,
            year=now.year,
            interactions=1,
        )
    else:
        token_usage.usage = token_usage.usage + tokens
        token_usage.interactions = token_usage.interactions + 1
        token_usage.prompt_token_usage = token_usage.prompt_token_usage + input_tokens
        token_usage.output_token_usage = token_usage.output_token_usage + output_tokens

    session.add(token_usage)
    await session.commit()
    return token_usage.usage


async def get_or_create_user(session: AsyncSession, username: str) -> User:
    """get User from database, create one if it doesn't exist"""
    user = await get_user(session, username, create=True)

    if not user:
        # if user is none, then it wasn't in the database and we were unable to create it
        logger.error(f"Error getting or creating user: {username}")
        raise HTTPException(status_code=500, detail=f"Error creating user {username}")

    return user


async def __get_token_usage(
    session: AsyncSession, user: User, month: int, year: int
) -> TokenUsage | None:
    """helper function to get token usage from database for User for specified month and year"""

    result = await session.exec(
        select(TokenUsage)
        .where(TokenUsage.user_id == user.id)
        .where(TokenUsage.month == month)
        .where(TokenUsage.year == year)
    )
    return result.one_or_none()


async def __get_role(session: AsyncSession, name: str) -> Role:
    """helper function to get a role with a specified name"""
    roles = await session.exec(select(Role).where(Role.name == name))
    return roles.one()


async def __create_user(session: AsyncSession, username: str) -> User | None:
    """helper function to create a user if they don't exist and return User object"""
    role = await __get_role(session, DEFAULT_USER_ROLE)
    user = User(username=username, role_id=role.id)
    try:
        user = await create_user_if_not_exists(session, user, should_commit=True)
    except IntegrityError as e:
        await session.rollback()
        logger.error(e)
        # got an integrity error trying to create
        # maybe there was a race condition and the user got created by another session
        # try selecting one more time if still not found, we'll return None and the caller will handle it
        users = await session.exec(select(User).where(User.username == username))
        user = users.one_or_none()
    return user
