from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo.database import Database

from auth import APPROVER_ROLES, get_current_user, require_roles
from database import get_db
from schemas.ai_schema import (
    AttendanceAdviceRequest,
    ProofCheckRequest,
    RequestSummaryRequest,
    SmartFillRequest,
)
from services.ai_service import (
    AIConfigurationError,
    AIInvalidResponseError,
    AIRateLimitError,
    AITimeoutError,
    generate_attendance_advice,
    generate_request_summary,
    get_ai_status,
    proof_consistency_check,
    smart_fill_request,
)

router = APIRouter(prefix="/ai", tags=["AGENTIX AI Assistant"])


@router.get("/status")
def ai_status(
    ping: bool = Query(default=False),
    current_user: dict = Depends(get_current_user),
):
    return get_ai_status(ping=ping)


def _raise_ai_http_error(exc: Exception) -> None:
    if isinstance(exc, AIConfigurationError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"AI_CONFIG_MISSING: {exc}",
        )
    if isinstance(exc, AITimeoutError):
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(exc))
    if isinstance(exc, AIRateLimitError):
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    if isinstance(exc, AIInvalidResponseError):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.post("/smart-fill")
def ai_smart_fill(
    payload: SmartFillRequest,
    current_user: dict = Depends(get_current_user),
):
    try:
        return smart_fill_request(payload.prompt)
    except Exception as exc:
        _raise_ai_http_error(exc)


@router.post("/proof-check")
def ai_proof_check(
    payload: ProofCheckRequest,
    current_user: dict = Depends(require_roles(APPROVER_ROLES | {"student"})),
    db: Database = Depends(get_db),
):
    if current_user["role"] == "student":
        req_doc = db.permission_requests.find_one({"app_id": payload.app_id})
        if not req_doc or req_doc["student_id"] != current_user["user_id"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    try:
        return proof_consistency_check(db, payload.app_id)
    except Exception as exc:
        _raise_ai_http_error(exc)


@router.post("/request-summary")
def ai_request_summary(
    payload: RequestSummaryRequest,
    current_user: dict = Depends(require_roles(APPROVER_ROLES)),
    db: Database = Depends(get_db),
):
    try:
        return generate_request_summary(db, payload.app_id)
    except Exception as exc:
        _raise_ai_http_error(exc)


@router.post("/attendance-advice")
def ai_attendance_advice(
    payload: AttendanceAdviceRequest,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    target_id = payload.student_id or current_user["user_id"]
    if current_user["role"] == "student" and target_id != current_user["user_id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Students can only query their own attendance advice.")
    return generate_attendance_advice(db, target_id)
