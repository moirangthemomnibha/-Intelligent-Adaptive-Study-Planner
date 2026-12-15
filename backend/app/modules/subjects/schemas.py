from datetime import date
from pydantic import BaseModel, Field, field_validator


class SubjectCreate(BaseModel):
    student_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=100)
    exam_date: date
    exam_weight: float = Field(default=1.0, ge=0)

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value


class SubjectRead(SubjectCreate):
    id: int