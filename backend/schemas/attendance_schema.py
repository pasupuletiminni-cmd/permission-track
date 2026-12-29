from typing import Optional
from pydantic import BaseModel, Field


class AttendanceUpdateRequest(BaseModel):
    student_id: str = Field(..., min_length=2)
    present_days: int = Field(..., ge=0)
    total_days: int = Field(..., gt=0)
    source: Optional[str] = "Teacher-entered attendance (Prototype)"
    monthly_quota_used: Optional[int] = Field(default=None, ge=0)
