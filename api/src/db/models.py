import logging
import re
from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, field_validator
from sqlalchemy import Column, String, DateTime, Text
from sqlmodel import Field, Index, Relationship, SQLModel, select
from sqlmodel.ext.asyncio.session import AsyncSession

from pgvector.sqlalchemy import Vector

logger = logging.getLogger(__name__)


class ReportJobStatus(str, Enum):
    """Enum for ReportJob status values."""

    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class RoleBase(SQLModel):
    name: str = Field(sa_column=Column("name", String, unique=True, nullable=False))
    token_quota: int


class UserBase(SQLModel):
    username: str = Field(
        sa_column=Column("username", String, unique=True, nullable=False)
    )


class TokenUsageBase(SQLModel):
    usage: int
    prompt_token_usage: int
    output_token_usage: int
    interactions: int = 0


class UserTokenUsage(BaseModel):
    username: str
    token_quota: int
    usage: int
    prompt_token_usage: int
    output_token_usage: int
    month: int
    year: int
    interactions: int


class Role(RoleBase, table=True):
    id: int = Field(default=None, nullable=False, primary_key=True)

    # Reverse property to the User model
    users: List["User"] = Relationship(back_populates="role")


class User(UserBase, table=True):
    id: int = Field(default=None, nullable=False, primary_key=True)
    role_id: int = Field(foreign_key="role.id")

    # Join property to get the role itself
    role: Role = Relationship(
        back_populates="users", sa_relationship_kwargs={"lazy": "selectin"}
    )

    # Reverse property to the TokenUsage model
    token_usage: List["TokenUsage"] = Relationship(
        back_populates="user", sa_relationship_kwargs={"lazy": "selectin"}
    )

    # Reverse property to the ReportJob model
    report_jobs: List["ReportJob"] = Relationship(
        back_populates="user", sa_relationship_kwargs={"lazy": "selectin"}
    )

    __table_args__ = (
        # Create an index on the 'username' column
        Index("ix_username", "username"),
    )


class TokenUsage(TokenUsageBase, table=True):
    user_id: int = Field(foreign_key="user.id", primary_key=True)
    month: int = Field(primary_key=True)
    year: int = Field(primary_key=True)

    # Join property to get the role itself
    user: User = Relationship(back_populates="token_usage")


# Fact System Models
class AtomicFactBase(SQLModel):
    fact_text: str = Field(sa_column=Column("fact_text", Text, nullable=False))
    source: Optional[str] = Field(default=None, max_length=255)
    is_active: bool = Field(default=True)


class AtomicFact(AtomicFactBase, table=True):
    id: int = Field(default=None, nullable=False, primary_key=True)
    created_at: datetime = Field(
        default=None,
        sa_column=Column(
            "created_at", DateTime, nullable=False, default=datetime.utcnow
        ),
    )
    updated_at: datetime = Field(
        default=None,
        sa_column=Column(
            "updated_at",
            DateTime,
            nullable=False,
            default=datetime.utcnow,
            onupdate=datetime.utcnow,
        ),
    )
    embedding: List[float] = Field(
        sa_column=Column("embedding", Vector(768), nullable=False)
    )

    __table_args__ = (
        Index("ix_atomicfact_is_active", "is_active"),
        Index("ix_atomicfact_created_at", "created_at"),
    )


class FactLearningQueueBase(SQLModel):
    fact_text: str = Field(sa_column=Column("fact_text", Text, nullable=False))
    source_session_id: Optional[str] = Field(default=None, max_length=255)
    source_context: Optional[str] = Field(
        default=None, sa_column=Column("source_context", Text)
    )
    status: str = Field(
        default="pending", max_length=20
    )  # pending, approved, rejected, duplicate
    reviewed_by: str = Field(default=None, max_length=255)
    review_notes: str = Field(default=None, sa_column=Column("review_notes", Text))


class FactLearningQueue(FactLearningQueueBase, table=True):
    id: Optional[int] = Field(default=None, nullable=False, primary_key=True)
    created_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(
            "created_at", DateTime, nullable=False, default=datetime.utcnow
        ),
    )
    reviewed_at: Optional[datetime] = Field(
        default=None, sa_column=Column("reviewed_at", DateTime, nullable=True)
    )
    embedding: List[float] = Field(
        sa_column=Column("embedding", Vector(768), nullable=False)
    )

    __table_args__ = (
        Index("ix_factlearningqueue_status", "status"),
        Index("ix_factlearningqueue_created_at", "created_at"),
    )


# Report System Models
class ReportJobBase(SQLModel):
    user_id: int = Field(foreign_key="user.id")
    month: str = Field(max_length=7)  # Format: "YYYY-MM"
    status: ReportJobStatus = Field(
        default=ReportJobStatus.QUEUED, sa_column=Column("status", String)
    )  # queued, processing, completed, failed, cancelled
    progress_percent: int = Field(default=0)
    error_message: Optional[str] = Field(
        default=None, sa_column=Column("error_message", Text)
    )
    s3_key: Optional[str] = Field(
        default=None, max_length=500
    )  # Path to generated PDF in S3
    config_used: str = Field(default="default", max_length=50)  # Which config was used

    @field_validator("month")
    @classmethod
    def validate_month_format(cls, v: str) -> str:
        if not re.match(r"^\d{4}-\d{2}$", v):
            raise ValueError("Month must be in YYYY-MM format")
        return v


class ReportJob(ReportJobBase, table=True):
    id: int = Field(default=None, nullable=False, primary_key=True)
    created_at: datetime = Field(
        default=None,
        sa_column=Column(
            "created_at", DateTime, nullable=False, default=datetime.utcnow
        ),
    )
    started_at: Optional[datetime] = Field(
        default=None, sa_column=Column("started_at", DateTime, nullable=True)
    )
    completed_at: Optional[datetime] = Field(
        default=None, sa_column=Column("completed_at", DateTime, nullable=True)
    )

    # Relationship to user
    user: User = Relationship(back_populates="report_jobs")

    __table_args__ = (
        Index("ix_reportjob_user_id", "user_id"),
        Index("ix_reportjob_status", "status"),
        Index("ix_reportjob_created_at", "created_at"),
        Index("ix_reportjob_month", "month"),
    )


# Helper functions
async def create_role_if_not_exists(
    session: AsyncSession, role: Role, should_commit: bool = True
) -> Role:
    roles_found_result = await session.exec(select(Role).where(Role.name == role.name))
    db_role = roles_found_result.first()
    if db_role:
        logger.info(f"Role {role.name} found. Skipping creation")
        return db_role

    logger.info(f"Creating role: {role.name}")
    session.add(role)

    if should_commit:
        await session.commit()
        await session.refresh(role)

    return role


async def create_user_if_not_exists(
    session: AsyncSession, user: User, should_commit: bool = True
) -> User:
    user_found_result = await session.exec(
        select(User).where(User.username == user.username)
    )
    db_user = user_found_result.first()
    if db_user:
        logger.info(f"User {user.username} found. Skipping creation")
        return db_user

    logger.info(f"Creating user: {user.username}")
    session.add(user)

    if should_commit:
        await session.commit()
        await session.refresh(user)

    return user
