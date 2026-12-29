import re
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field, model_validator


def validate_password_strength(password: str) -> str:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if not re.search(r"[A-Z]", password):
        raise ValueError("Password must include at least one uppercase letter.")
    if not re.search(r"[a-z]", password):
        raise ValueError("Password must include at least one lowercase letter.")
    if not re.search(r"\d", password):
        raise ValueError("Password must include at least one number.")
    if not re.search(r"[^A-Za-z0-9]", password):
        raise ValueError("Password must include at least one special character.")
    return password


class LoginRequest(BaseModel):
    identifier: Optional[str] = None
    email: Optional[str] = None
    password: str = Field(..., min_length=1)
    portal: Literal["student", "faculty", "hod_admin", "verifier"]

    @model_validator(mode="after")
    def ensure_identifier(self):
        if not self.identifier and self.email:
            self.identifier = self.email
        if not self.identifier or not self.identifier.strip():
            raise ValueError("Email, student registration number, or employee ID is required.")
        self.identifier = self.identifier.strip()
        return self


class RegisterRequest(BaseModel):
    full_name: Optional[str] = None
    name: Optional[str] = None
    email: EmailStr
    registration_number: Optional[str] = None
    roll_number: Optional[str] = None
    employee_id: Optional[str] = None
    department: str = Field(..., min_length=2, max_length=100)
    year: Optional[str] = "3rd Year"
    semester: Optional[str] = "6th Sem"
    phone_number: Optional[str] = None
    designation: Optional[str] = None
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: Optional[str] = None
    invitation_code: Optional[str] = None
    role: Optional[str] = "student"

    @model_validator(mode="after")
    def normalize_and_validate(self):
        resolved_name = (self.full_name or self.name or "").strip()
        if len(resolved_name) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        self.full_name = resolved_name
        self.name = resolved_name

        resolved_reg = (self.registration_number or self.roll_number or "").strip().upper() or None
        self.registration_number = resolved_reg
        self.roll_number = resolved_reg

        if self.confirm_password is not None and self.password != self.confirm_password:
            raise ValueError("Password and confirm password do not match.")

        validate_password_strength(self.password)

        if self.phone_number is not None and self.phone_number.strip():
            digits = re.sub(r"\D", "", self.phone_number)
            if len(digits) < 7 or len(digits) > 15:
                raise ValueError("Phone number must contain between 7 and 15 digits.")
            self.phone_number = self.phone_number.strip()

        return self


class VerifyEmailRequest(BaseModel):
    token: str = Field(..., min_length=6)
    email: Optional[EmailStr] = None


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class ForgotPasswordRequest(BaseModel):
    identifier: Optional[str] = None
    email: Optional[str] = None

    @model_validator(mode="after")
    def resolve_identifier(self):
        val = (self.identifier or self.email or "").strip()
        if len(val) < 2:
            raise ValueError("Registered email or identifier is required.")
        self.identifier = val
        return self


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=6)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: Optional[str] = None

    @model_validator(mode="after")
    def validate_reset(self):
        if self.confirm_password is not None and self.new_password != self.confirm_password:
            raise ValueError("New password and confirm password do not match.")
        validate_password_strength(self.new_password)
        return self


class CreateStaffUserRequest(BaseModel):
    full_name: Optional[str] = None
    name: Optional[str] = None
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    role: Literal["student", "faculty", "coordinator", "hod", "admin", "guard", "verifier"]
    department: str = Field(..., min_length=2, max_length=100)
    employee_id: Optional[str] = None
    registration_number: Optional[str] = None
    roll_number: Optional[str] = None
    designation: Optional[str] = None
    year: Optional[str] = None
    semester: Optional[str] = None
    phone_number: Optional[str] = None

    @model_validator(mode="after")
    def normalize_staff(self):
        resolved = (self.full_name or self.name or "").strip()
        if len(resolved) < 2:
            raise ValueError("Full name is required.")
        self.full_name = resolved
        self.name = resolved
        reg = (self.registration_number or self.roll_number or "").strip().upper() or None
        self.registration_number = reg
        self.roll_number = reg
        validate_password_strength(self.password)
        return self


class CreateStaffInvitationRequest(BaseModel):
    role: Literal["faculty", "coordinator", "hod", "admin", "guard", "verifier"]
    department: str = Field(..., min_length=2, max_length=100)
    designation: Optional[str] = None
    bound_email: Optional[EmailStr] = None
    expires_hours: int = Field(default=72, ge=1, le=720)


class UpdateUserStatusRequest(BaseModel):
    account_status: Literal["active", "inactive", "suspended"]
