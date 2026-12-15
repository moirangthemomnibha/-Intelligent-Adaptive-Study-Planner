"""Uploaded study material used by the AI agent."""

from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class AgentDocument(SQLModel, table=True):
    """Text extracted from a file the student attached to the agent."""

    id: int | None = Field(default=None, primary_key=True)

    student_id: int = Field(foreign_key="student.id", index=True)

    filename: str

    extension: str = ""

    content: str

    characters: int = 0

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
