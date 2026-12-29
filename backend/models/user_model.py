from datetime import datetime, timezone
from typing import Literal, Optional
from pydantic import BaseModel, Field


UserRole = Literal["student", "faculty", "coordinator", "hod", "admin", "guard", "verifier"]


class UserModel(BaseModel):
    user_id: str
    full_name: str
    name: str
    email: str
    registration_number: Optional[str] = None
    roll_number: Optional[str] = None
    employee_id: Optional[str] = None
    department: str
    year: Optional[str] = None
    semester: Optional[str] = None
    phone_number: Optional[str] = None
    designation: Optional[str] = None
    role: UserRole
    password_hash: str
    email_verified: bool = False
    account_status: Literal["active", "inactive", "suspended"] = "active"
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    last_login: Optional[str] = None
