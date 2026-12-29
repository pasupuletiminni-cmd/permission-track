from datetime import datetime, timezone
from typing import Optional
from pydantic import BaseModel, Field


class AuditLogModel(BaseModel):
    log_id: str
    sequence: int
    app_id: str
    actor_id: str
    action: str
    details: Optional[str] = ""
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    prev_hash: str
    curr_hash: str


class DigitalPassModel(BaseModel):
    pass_id: str
    app_id: str
    student_id: str
    secret_reference: str
    one_time_use: bool = True
    used: bool = False
    used_at: Optional[str] = None
    last_used_step: Optional[int] = None
    valid_from: str
    expiry: str
    status: str = "ACTIVE"
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class VerificationRecordModel(BaseModel):
    verification_id: str
    pass_id: Optional[str] = None
    app_id: str
    verifier_id: str
    submitted_code_hash: str
    success: bool
    reason: str
    time_step_used: Optional[int] = None
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
