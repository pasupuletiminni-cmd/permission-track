from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pymongo.database import Database

from auth import APPROVER_ROLES, get_current_user, require_roles
from database import get_db
from schemas.attendance_schema import AttendanceUpdateRequest
from services.attendance_adapter import (
    evaluate_eligibility,
    import_attendance_csv,
    upsert_attendance_record,
)
from services.crypto_service import append_audit_log

router = APIRouter(prefix="/attendance", tags=["Attendance & Eligibility"])


@router.get("/me")
def get_my_attendance(
    current_user: dict = Depends(require_roles(["student"])),
    db: Database = Depends(get_db),
):
    return evaluate_eligibility(db, current_user["user_id"])


@router.get("/{student_id}")
def get_student_attendance(
    student_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    if current_user["role"] == "student" and current_user["user_id"] != student_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Students can only view their own attendance records.",
        )
    if current_user["role"] not in ({"student"} | APPROVER_ROLES):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    student = db.users.find_one({"user_id": student_id, "role": "student"}, {"_id": 0, "password_hash": 0})
    if not student:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")

    elig = evaluate_eligibility(db, student_id)
    elig["student"] = student
    return elig


@router.get("/{student_id}/eligibility")
def get_student_eligibility(
    student_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    if current_user["role"] == "student" and current_user["user_id"] != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    if current_user["role"] not in ({"student"} | APPROVER_ROLES):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    return evaluate_eligibility(db, student_id)


@router.post("/import")
async def import_csv_attendance(
    file: UploadFile = File(...),
    current_user: dict = Depends(require_roles(["admin"])),
    db: Database = Depends(get_db),
):
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please upload a valid .csv file.")
    csv_bytes = await file.read()
    try:
        summary = import_attendance_csv(db, csv_bytes, actor_id=current_user["user_id"])
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return summary


@router.post("/teacher-update")
def teacher_update_attendance(
    payload: AttendanceUpdateRequest,
    current_user: dict = Depends(require_roles(APPROVER_ROLES)),
    db: Database = Depends(get_db),
):
    student = db.users.find_one({"user_id": payload.student_id, "role": "student"})
    if not student:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    try:
        updated = upsert_attendance_record(
            db,
            student_id=payload.student_id,
            present_days=payload.present_days,
            total_days=payload.total_days,
            source=payload.source or "Teacher-entered attendance (Prototype)",
            monthly_quota_used=payload.monthly_quota_used,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=current_user["user_id"],
        action="ATTENDANCE_MANUAL_UPDATE",
        details=f"Updated {payload.student_id}: {payload.present_days}/{payload.total_days} ({updated['attendance_pct']}%)",
    )
    return evaluate_eligibility(db, payload.student_id)
