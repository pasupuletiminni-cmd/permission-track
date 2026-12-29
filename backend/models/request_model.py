from datetime import datetime, timezone
from typing import Literal, Optional
from pydantic import BaseModel, Field


RequestStatus = Literal[
    "DRAFT",
    "SUBMITTED",
    "UNDER_REVIEW",
    "INFO_REQUESTED",
    "RESUBMITTED",
    "APPROVED",
    "APPROVED_LOCKED",
    "REJECTED",
    "CANCELLED",
    "CHECKED_IN",
    "CHECKED_OUT",
    "CLOSED",
]


class PermissionRequestModel(BaseModel):
    app_id: str
    student_id: str
    category: str
    venue: str
    date: str
    start_time: str
    end_time: str
    time_slot: str
    short_reason: str
    detailed_description: str
    additional_info: Optional[str] = ""
    document_ids: list[str] = Field(default_factory=list)
    workflow_id: str
    workflow_stages: list[dict] = Field(default_factory=list)
    current_stage_index: int = 0
    current_stage: str = "Submitted"
    assigned_role: Optional[str] = None
    status: RequestStatus = "DRAFT"
    locked: bool = False
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class UploadedDocumentModel(BaseModel):
    document_id: str
    app_id: str
    student_id: str
    filename: str
    content_type: str
    file_size: int
    file_hash: str
    storage_reference: str
    extracted_text: str = ""
    ocr_note: str = ""
    duplicate_of: Optional[str] = None
    duplicate_warning: Optional[str] = None
    verification_status: str = "Uploaded"
    reviewer_notes: str = ""
    uploaded_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ApprovalActionModel(BaseModel):
    action_id: str
    app_id: str
    actor_id: str
    actor_name: str
    actor_role: str
    action: str
    comments: str = ""
    stage: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
