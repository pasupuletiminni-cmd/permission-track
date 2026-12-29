from typing import Literal, Optional
from pydantic import BaseModel, Field


class CreatePermissionRequest(BaseModel):
    category: str = Field(..., min_length=2, max_length=80)
    venue: str = Field(..., min_length=2, max_length=160)
    date: str = Field(..., min_length=8, max_length=32)
    start_time: str = Field(..., min_length=3, max_length=20)
    end_time: str = Field(..., min_length=3, max_length=20)
    short_reason: str = Field(..., min_length=3, max_length=200)
    detailed_description: str = Field(..., min_length=5, max_length=3000)
    additional_info: Optional[str] = ""
    document_ids: list[str] = Field(default_factory=list)
    submit: bool = True


class UpdatePermissionRequest(BaseModel):
    category: Optional[str] = None
    venue: Optional[str] = None
    date: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    short_reason: Optional[str] = None
    detailed_description: Optional[str] = None
    additional_info: Optional[str] = None
    document_ids: Optional[list[str]] = None


class RequestActionPayload(BaseModel):
    action: Literal["SUBMIT", "APPROVE", "FORWARD", "REQUEST_INFO", "RESUBMIT", "REJECT", "CANCEL"]
    comments: Optional[str] = ""


class DocumentReviewPayload(BaseModel):
    verification_status: Literal[
        "Uploaded",
        "Pending Verification",
        "Verified by Reviewer",
        "Additional Verification Required",
        "Rejected by Reviewer",
    ]
    reviewer_notes: Optional[str] = ""


class VerifyPassPayload(BaseModel):
    code: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    app_id: Optional[str] = None
