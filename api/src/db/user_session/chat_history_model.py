"""
PostgreSQL model for chat history (replaces DynamoDB).
"""
import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy import Column, String, JSON, Integer, DateTime, Index
from sqlmodel import Field, SQLModel

logger = logging.getLogger(__name__)


class ChatHistory(SQLModel, table=True):
    """PostgreSQL table for storing chat history."""
    
    session_id: str = Field(primary_key=True, max_length=255)
    history: List[Dict[str, Any]] = Field(
        sa_column=Column(JSON, nullable=False, default=list)
    )
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime, nullable=False, default=datetime.utcnow)
    )
    updated_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    )
    ttl: Optional[int] = Field(default=None, sa_column=Column(Integer, nullable=True))
    
    __table_args__ = (
        Index("ix_chat_history_session_id", "session_id"),
        Index("ix_chat_history_created_at", "created_at"),
    )

