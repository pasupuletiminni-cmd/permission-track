from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo.database import Database

from auth import get_current_user, require_roles
from database import get_db
from services.crypto_service import verify_audit_chain

router = APIRouter(prefix="/audit", tags=["Tamper-Evident Audit Trail"])


@router.get("")
def list_recent_audit_logs(
    app_id: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: dict = Depends(require_roles(["hod", "admin"])),
    db: Database = Depends(get_db),
):
    query = {"app_id": app_id} if app_id else {}
    logs = list(db.audit_logs.find(query, {"_id": 0}).sort([("timestamp", -1), ("sequence", -1)]).limit(limit))
    return {"logs": logs}


@router.get("/{app_id}")
def get_application_audit_logs(
    app_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    if app_id == "SYSTEM":
        if current_user["role"] not in {"hod", "admin"}:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only HOD or Admin can inspect SYSTEM audit logs.")
    else:
        req_doc = db.permission_requests.find_one({"app_id": app_id}, {"_id": 0})
        if not req_doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")
        if current_user["role"] == "student" and req_doc["student_id"] != current_user["user_id"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    logs = list(db.audit_logs.find({"app_id": app_id}, {"_id": 0}).sort("sequence", 1))
    return {"app_id": app_id, "logs": logs}


@router.get("/{app_id}/verify")
def verify_application_audit_chain(
    app_id: str,
    current_user: dict = Depends(require_roles(["hod", "admin"])),
    db: Database = Depends(get_db),
):
    return verify_audit_chain(db, app_id)
