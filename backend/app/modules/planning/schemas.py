from pydantic import BaseModel, Field
from datetime import date
from uuid import UUID
from app.modules.planning.preferred_time_schemas import PreferredStudyTimeCreate

class PlanRequest(BaseModel):
    student_id: int
    horizon_days: int = Field(default=7, ge=1, le=30)
    available_minutes_per_day: int = Field(default=180, gt=0, le=1440)
    start_date: date | None = None

class PlannedSession(BaseModel):
    topic_id: int
    topic_name: str
    day: str
    duration_minutes: int
    priority_score: float
    reason: str
    start_minute: int | None = None
    subject_id: int | None = None
    subject_name: str | None = None


class PlanSettingsCreate(BaseModel):
    student_id: int
    plan_start: date
    plan_days: int = Field(default=7, ge=1, le=30)


class PlanSettingsRead(BaseModel):
    id: int
    student_id: int
    plan_start: date
    plan_days: int

class TimetableApproval(BaseModel):
    student_id: int
    proposal_id: UUID


class TimetableSettings(BaseModel):
    student_id: int
    break_minutes: int = Field(ge=0, le=120)


class AvailabilityUpdate(BaseModel):
    student_id: int
    windows: list[PreferredStudyTimeCreate] = Field(max_length=168)
