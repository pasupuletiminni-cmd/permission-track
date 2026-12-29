from datetime import datetime, timezone
from typing import Optional
from pydantic import BaseModel, Field


class SubjectAttendance(BaseModel):
    subject_code: str
    subject_name: str
    attended: int
    total: int
    percentage: float


class AttendanceRecordModel(BaseModel):
    student_id: str
    attendance_pct: float
    present_days: int
    total_days: int
    monthly_quota_used: int = 0
    subjects: list[SubjectAttendance] = Field(default_factory=list)
    last_synced_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    source: str = "Simulated ERP Data — API-ready integration"
