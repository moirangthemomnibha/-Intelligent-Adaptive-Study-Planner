from datetime import date
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from uuid import UUID


class AgentRequest(BaseModel):
    student_id: int
    intent: str

    approval_mode: Literal[
        "suggest_only",
        "ask_before_changes"
    ] = "ask_before_changes"

    available_minutes_per_day: int = Field(default=180, gt=0)
    horizon_days: int = Field(default=7, ge=1, le=30)


class AgentProposal(BaseModel):
    summary: str
    actions: list[dict] = Field(default_factory=list)
    requires_confirmation: bool = False


class AgentConfirmRequest(BaseModel):
    student_id: int
    start_date: date
    horizon_days: int = Field(ge=1, le=30)
    available_minutes_per_day: int = Field(gt=0)
    generated_plan: list[dict]
    proposal_message_id: Literal[None] = None


class AgentPlanApprovalRequest(BaseModel):
    student_id: int
    proposal_message_id: int = Field(gt=0)


class AgentChatRequest(BaseModel):
    student_id: int
    message: str = Field(min_length=1, max_length=10000)
    conversation_history: list[dict] = Field(default_factory=list)

class AgentChatResponse(BaseModel):
    success: bool
    response: str
    actions: list[dict] = Field(default_factory=list)


class AgentAskRequest(BaseModel):
    """Any question, plus an optional attached notes file."""

    student_id: int

    message: str = Field(default="", max_length=20000)

    conversation_history: list[dict] = Field(default_factory=list)

    document_id: int | None = None
    conversation_id: int | None = Field(default=None, gt=0)
    request_id: UUID | None = None
    regenerate_message_id: int | None = Field(default=None, gt=0)

    action: Literal["ask", "quiz", "flashcards", "summary", "timetable"] = "ask"

    available_minutes_per_day: int = Field(default=180, gt=0)
    horizon_days: int = Field(default=7, ge=1, le=30)


class AgentAskResponse(BaseModel):
    success: bool
    response: str

    mode: Literal["ai", "local"] = "ai"

    notice: str | None = None

    actions: list[dict] = Field(default_factory=list)
    messages: list[dict] = Field(default_factory=list)


class AgentDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    extension: str
    characters: int

class FlashcardProgressRequest(BaseModel):
    student_id: int
    index: int = Field(ge=0, lt=30)
    status: Literal["known", "difficult"]
