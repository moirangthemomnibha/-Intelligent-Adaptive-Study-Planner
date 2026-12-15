from datetime import date
from pydantic import BaseModel, Field

class SessionUpdate(BaseModel):
    status: str = Field(pattern="^(completed|missed|partial)$")
    actual_minutes: int | None = Field(default=None, ge=0)
    reflection: str | None = None


class SessionMove(BaseModel):
    day: date
    start_minute: int = Field(ge=0, lt=1440, strict=True)
