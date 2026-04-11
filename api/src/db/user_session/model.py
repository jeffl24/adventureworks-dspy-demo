from datetime import date, datetime
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, ValidationError
from sqlalchemy import BOOLEAN, Column, DateTime, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


class PlanningStep(BaseModel):
    """Data for a single planning step"""

    id: str
    agent_name: str
    agent_description: str
    selection_reasoning: Optional[str] = None
    status: str
    step_number: int
    results_summary: Optional[str] = None
    detailed_results: Optional[Any] = None
    agent_answer: Optional[str] = None
    error: Optional[str] = None
    timestamp: int


class PlanningSession(BaseModel):
    """Data for a planning session"""

    session_id: str
    original_query: str
    current_query: Optional[str] = None
    max_turns: int
    steps: List[PlanningStep] = Field(default_factory=list)
    status: str  # 'active', 'completed', 'error', or 'needs_clarification'
    start_time: int
    end_time: Optional[int] = None


class ChatItemMetadata(BaseModel):
    question_tokens: int
    sources: List[dict] = Field(default_factory=list)
    queries: List[str] = Field(default_factory=list)
    requests: List[dict] = Field(default_factory=list)
    planning_session: Optional[PlanningSession] = None

    @staticmethod
    def decoder(obj_dict: dict) -> Optional["ChatItemMetadata"]:
        try:
            # Use Pydantic's parsing and validation directly
            return ChatItemMetadata(**obj_dict)
        except ValidationError as e:
            print(f"Decoder error: {e}")
            return None


# used for a single row in the Postgres usersession table
class UserSession(SQLModel, table=True):
    # primary keys
    username: str = Field(sa_column=Column("username", String, nullable=False))
    session_id: str = Field(default=None, nullable=False, primary_key=True)

    # datetime fields
    date_created: datetime = Field(
        default=None, sa_column=Column(DateTime, nullable=False)
    )
    last_date_updated: datetime = Field(
        default=None, sa_column=Column(DateTime, nullable=False)
    )

    summary_title: str = Field(default=None, sa_column=Column(String, nullable=False))
    is_deleted: bool = Field(default=False, sa_column=Column(BOOLEAN, nullable=False))
    chat_items_metadata: list[ChatItemMetadata] = Field(
        default=None, sa_column=Column(JSONB)
    )
