import logging
import time
from copy import deepcopy
from pprint import pprint
from typing import Any, Dict, List
from datetime import datetime

from sqlmodel.ext.asyncio.session import AsyncSession
from sqlalchemy import select, delete

from src.db.user_session.chat_history_model import ChatHistory
from src.app_config.environment import ENVIRONMENT

HISTORY_TTL_DAYS = 90
HISTORY_TTL_SECONDS = HISTORY_TTL_DAYS * 24 * 60 * 60

# Important! - this must be an even number to guarantee we don't get HumanMessages without AIMessages and vice versa
# This number must also be twice the number of questions that you want to save
# to factor in that questions and answers are separate messages
MAX_RETRIEVED_HISTORY_SIZE = 20  # 10 questions and 10 answers

logger = logging.getLogger(__name__)


class Message:
    """Simple message class to replace LangChain's BaseMessage"""

    def __init__(self, content: str, message_type: str):
        self.content = content
        self.type = message_type

    def to_dict(self) -> Dict[str, Any]:
        return {"type": self.type, "data": {"content": self.content}}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Message":
        return cls(content=data["data"]["content"], message_type=data["type"])


class HumanMessage(Message):
    """Human message type"""

    def __init__(self, content: str):
        super().__init__(content, "human")


class AIMessage(Message):
    """AI message type"""

    def __init__(self, content: str):
        super().__init__(content, "ai")


class CustomChatMessageHistory:
    """
    PostgreSQL-based chat message history implementation (replaces DynamoDB).
    """

    def __init__(
        self,
        session_id: str,
        db_session: AsyncSession,
        ttl: int = HISTORY_TTL_SECONDS,
    ):
        self.session_id = session_id
        self.db_session = db_session
        self.ttl = ttl

    async def add_user_message(self, message: str) -> None:
        """Add a user message to the history"""
        await self._add_message(HumanMessage(message))

    async def add_ai_message(self, message: str) -> None:
        """Add an AI message to the history"""
        await self._add_message(AIMessage(message))

    async def _add_message(self, message: Message) -> None:
        """Add a message to PostgreSQL"""
        try:
            # Get current history
            result = await self.db_session.exec(
                select(ChatHistory).where(ChatHistory.session_id == self.session_id)
            )
            chat_history = result.scalar_one_or_none()

            if chat_history:
                history = chat_history.history.copy()
            else:
                history = []
                chat_history = ChatHistory(session_id=self.session_id, history=[])

            # Add new message
            history.append(message.to_dict())

            # Calculate TTL (current time + TTL seconds)
            ttl_timestamp = int(time.time()) + self.ttl

            # Update item in PostgreSQL
            chat_history.history = history
            chat_history.ttl = ttl_timestamp
            chat_history.updated_at = datetime.utcnow()
            
            if not chat_history.created_at:
                chat_history.created_at = datetime.utcnow()

            self.db_session.add(chat_history)
            await self.db_session.commit()
            await self.db_session.refresh(chat_history)

        except Exception as e:
            logger.error(f"Error adding message to PostgreSQL: {e}")
            await self.db_session.rollback()
            raise

    async def get_messages(self) -> List[Message]:
        """
        Get messages from PostgreSQL, with size limiting
        @return: list of Message objects, removing the earliest question/answer if we're already at the max size
        """
        try:
            result = await self.db_session.exec(
                select(ChatHistory).where(ChatHistory.session_id == self.session_id)
            )
            chat_history = result.scalar_one_or_none()

            if not chat_history:
                return []

            history_data = chat_history.history
            retrieved_messages = [
                Message.from_dict(msg_data) for msg_data in history_data
            ]

            logger.info(f"Retrieving {len(retrieved_messages)} messages for session")

            if len(retrieved_messages) > 0:
                if len(retrieved_messages) == MAX_RETRIEVED_HISTORY_SIZE:
                    # removing the earliest question/answer from the chat history (each are in a separate message)
                    logger.info(
                        "Reached maximum chat history size. "
                        "Removing the earliest question/answer pair from history"
                    )
                    return retrieved_messages[2:]

            return retrieved_messages

        except Exception as e:
            logger.error(f"Error retrieving messages from PostgreSQL: {e}")
            return []

    @property
    async def messages(self) -> List[Message]:
        """Property accessor for messages (async)"""
        return await self.get_messages()


async def get_chat_message_history(
    session_id: str, db_session: AsyncSession
) -> CustomChatMessageHistory:
    """
    Get the chat message history for a given session
    @param session_id: session id
    @param db_session: database session
    @return: CustomChatMessageHistory for session_id
    """
    logger.info(f"Retrieving chat history for session {session_id}")

    return CustomChatMessageHistory(
        session_id=session_id,
        db_session=db_session,
        ttl=HISTORY_TTL_SECONDS,
    )


async def get_chat_messages(
    session_id: str, db_session: AsyncSession
) -> List[Dict[str, Any]]:
    """Get chat messages in a simplified format"""
    try:
        result = await db_session.exec(
            select(ChatHistory).where(ChatHistory.session_id == session_id)
        )
        chat_history = result.scalar_one_or_none()

        if not chat_history or not chat_history.history:
            logger.info(
                f"Could not find chat session with session id {session_id} in database"
            )
            return []

        chat_history_data = chat_history.history

        # extracts the questions and answers from the chat history and converts them into a simpler format
        extract_questions_and_answers = lambda messages: [
            {
                "question": messages[i]["data"][
                    "content"
                ],  # taken from the HumanMessages (even indexes)
                "answer": messages[i + 1]["data"][
                    "content"
                ],  # taken from the AIMessages (odd indexes)
            }
            for i in range(0, len(messages), 2)
            if i + 1 < len(messages)
        ]

        chat_messages = extract_questions_and_answers(chat_history_data)

        return chat_messages
    except Exception as e:
        logger.error(f"Error getting chat messages: {e}")
        return []


async def add_chat_history(
    session_id: str, question: str, answer: str, db_session: AsyncSession
) -> None:
    """
    Add a question and answer pair to the PostgreSQL chat history
    @param session_id: session id
    @param question: user question
    @param answer: AI answer
    @param db_session: database session
    """
    history = await get_chat_message_history(session_id, db_session)
    await history.add_user_message(question)
    await history.add_ai_message(answer)


# Backward compatibility functions (for code that doesn't have db_session)
def get_dynamodb_session_history(session_id: str) -> None:
    """
    DEPRECATED: This function is kept for backward compatibility but will raise an error.
    Use get_chat_message_history() with a db_session instead.
    """
    raise NotImplementedError(
        "DynamoDB is no longer supported. Use get_chat_message_history() with a db_session instead."
    )


def add_dynamodb_session_history(session_id: str, question: str, answer: str) -> None:
    """
    DEPRECATED: This function is kept for backward compatibility but will raise an error.
    Use add_chat_history() with a db_session instead.
    """
    raise NotImplementedError(
        "DynamoDB is no longer supported. Use add_chat_history() with a db_session instead."
    )


if __name__ == "__main__":
    # This won't work without a db_session, but keeping for backward compatibility
    logger.warning("This script requires a database session. Use async functions instead.")
