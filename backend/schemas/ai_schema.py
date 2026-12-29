from typing import Literal, Optional
from pydantic import BaseModel, Field


class SmartFillRequest(BaseModel):
    prompt: str = Field(..., min_length=4, max_length=1000)


class SmartFillResponse(BaseModel):
    category: str
    venue: str
    date: str
    start_time: str
    end_time: str
    short_reason: str
    detailed_description: str
    required_documents: list[str]
    mode: Literal["ai_live", "deterministic_fallback"]
    provider: str
    disclaimer: str


class ProofCheckRequest(BaseModel):
    app_id: str = Field(..., min_length=3)


class ProofConsistencyResponse(BaseModel):
    app_id: str
    summary: str
    review_risk: Literal["Low", "Medium", "High"]
    risk_label: str
    matches: dict
    mismatch_warnings: list[str]
    missing_information: list[str]
    suggested_questions: list[str]
    ocr_status: str
    mode: Literal["ai_live", "deterministic_fallback"]
    disclaimer: str


class RequestSummaryRequest(BaseModel):
    app_id: str = Field(..., min_length=3)


class RequestSummaryResponse(BaseModel):
    app_id: str
    summary: str
    attendance_pct: float
    meets_requirement: bool
    document_count: int
    mode: Literal["ai_live", "deterministic_fallback"]


class AttendanceAdviceRequest(BaseModel):
    student_id: Optional[str] = None


class AttendanceAdviceResponse(BaseModel):
    student_id: str
    attendance_pct: float
    minimum_required: float
    eligible: bool
    advice: str
    classes_needed_for_75: int
    safe_skip_margin: int
    mode: Literal["ai_live", "deterministic_fallback"]
