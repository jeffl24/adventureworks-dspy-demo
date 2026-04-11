import logging
from typing import Sequence

from fastapi import Response, status
from sqlmodel import and_, select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.user_session.model import ChatItemMetadata, UserSession

logger = logging.getLogger(__name__)

# common database queries
username_and_session_id = lambda username, session_id: (
    and_(UserSession.username == username, UserSession.session_id == session_id)
)


async def save_user_session(
    user_session: UserSession, db_session: AsyncSession
) -> UserSession:
    db_session.add(user_session)
    await db_session.commit()
    return user_session


async def update_chat_items_metadata_for_session(
    username: str,
    session_id: str,
    chat_items_metadata: list[ChatItemMetadata],
    db_session: AsyncSession,
) -> None:
    update_stmt = (
        update(UserSession)
        .where(username_and_session_id(username, session_id))
        .values(chat_items_metadata=chat_items_metadata)
    )
    await db_session.exec(update_stmt)
    await db_session.commit()


async def mark_delete_user_session_metadata(
    username: str, session_id: str, db_session: AsyncSession
) -> Response:
    """
    Marks a session's metadata by marking its is_deleted flag to false. The application will ignore such sessions and
    not load them.
    """

    logger.info(f"Deleting chat sessions for {username} with session id {session_id}")

    update_delete_stmt = (
        update(UserSession)
        .where(username_and_session_id(username, session_id))
        .values({UserSession.is_deleted: True})
    )
    metadata_updated_row = await db_session.exec(update_delete_stmt)

    await db_session.commit()
    if metadata_updated_row.rowcount == 1:
        logger.info("Successfully deleted user session with id: " + session_id)
    else:
        logger.error("Could not delete user session with id: " + session_id)

    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def mark_delete_user_sessions_metadata(
    username: str, db_session: AsyncSession
) -> Response:
    """
    Marks all a user's session's metadata by marking its is_deleted flag to false.

    The application will ignore such sessions and not load them.
    """
    logger.info(f"Deleting all sessions belonging to user: {username}")

    update_delete_stmt = (
        update(UserSession)
        .where(UserSession.username == username)
        .values({UserSession.is_deleted: True})
    )

    try:
        result = await db_session.exec(update_delete_stmt)
        await db_session.commit()

        logger.info(
            f"Successfully marked {result.rowcount} sessions as deleted for username: {username}"
        )
    except Exception as e:
        logger.error(f"Error deleting sessions for username {username}: {str(e)}")

    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def get_unique_session_ids(
    username: str, db_session: AsyncSession
) -> Sequence[str]:
    stmt = (
        select(UserSession.session_id)
        .where(UserSession.username == username)
        .distinct()
    )
    result = await db_session.scalars(stmt)
    session_ids = result.all()  # Convert the result to a list
    return session_ids


async def select_all_user_sessions(
    username: str, db_session: AsyncSession
) -> list[UserSession]:
    select_stmt = select(UserSession).where(
        and_(UserSession.username == username, UserSession.is_deleted == False)
    )

    db_result = await db_session.exec(select_stmt)
    user_sessions = db_result.fetchall()

    return user_sessions


async def select_user_session_metadata(
    username: str, session_id: str, db_session: AsyncSession
) -> UserSession | None:
    select_stmt = select(UserSession).where(
        and_(username_and_session_id(username, session_id))
    )
    db_result = await db_session.exec(select_stmt)
    user_session = db_result.one_or_none()

    logger.info(f"Retrieving chat session for {username} with session id {session_id}")

    return (
        UserSession(
            username=user_session.username,
            session_id=user_session.session_id,
            date_created=user_session.date_created,
            last_date_updated=user_session.last_date_updated,
            summary_title=user_session.summary_title,
            is_deleted=user_session.is_deleted,
            chat_items_metadata=user_session.chat_items_metadata,
        )
        if user_session
        else None
    )


async def select_username_for_session_id(
    session_id: str, db_session: AsyncSession
) -> str | None:
    select_stmt = select(UserSession.username).where(
        UserSession.session_id == session_id
    )
    db_result = await db_session.exec(select_stmt)
    username = db_result.one_or_none()
    return username
