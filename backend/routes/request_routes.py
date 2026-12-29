from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pymongo.database import Database

from auth import APPROVER_ROLES, get_current_user, require_roles, sanitize_user
from config import get_settings
from database import get_db
from schemas.request_schema import (
    CreatePermissionRequest,
    DocumentReviewPayload,
    RequestActionPayload,
    UpdatePermissionRequest,
)
from services.attendance_adapter import evaluate_eligibility
from services.crypto_service import append_audit_log
from services.document_service import store_and_verify_document
from services.notification_service import create_notification
from services.workflow_engine import (
    EDITABLE_STATUSES,
    TERMINAL_STATUSES,
    create_permission_request,
    ensure_default_workflows,
    perform_workflow_action,
)

router = APIRouter(prefix="/requests", tags=["Permission Requests"])


def _enrich_request(db: Database, req_doc: dict) -> dict:
    item = {k: v for k, v in req_doc.items() if k != "_id"}
    student = db.users.find_one({"user_id": item["student_id"]}, {"_id": 0, "password_hash": 0})
    item["student"] = sanitize_user(student) if student else None
    item["eligibility"] = evaluate_eligibility(db, item["student_id"])
    item["documents"] = list(
        db.uploaded_documents.find({"app_id": item["app_id"]}, {"_id": 0}).sort("uploaded_at", -1)
    )
    item["approval_actions"] = list(
        db.approval_actions.find({"app_id": item["app_id"]}, {"_id": 0}).sort("timestamp", 1)
    )
    pass_doc = db.digital_passes.find_one(
        {"app_id": item["app_id"]},
        {"_id": 0, "secret_reference": 0},
    )
    item["digital_pass"] = pass_doc
    return item


@router.get("/categories/list")
def list_categories(current_user: dict = Depends(get_current_user), db: Database = Depends(get_db)):
    ensure_default_workflows(db)
    workflows = list(db.workflows.find({}, {"_id": 0}).sort("category", 1))
    return {"categories": workflows}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_request(
    payload: CreatePermissionRequest,
    current_user: dict = Depends(require_roles(["student"])),
    db: Database = Depends(get_db),
):
    req_doc = create_permission_request(db, current_user, payload.model_dump())
    return _enrich_request(db, req_doc)


@router.get("/me")
def list_my_requests(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    if current_user["role"] == "student":
        query: dict = {"student_id": current_user["user_id"]}
        if status_filter:
            query["status"] = status_filter
        items = list(db.permission_requests.find(query, {"_id": 0}).sort("created_at", -1))
        return {"requests": [_enrich_request(db, item) for item in items]}

    # Staff view of requests (assigned or department/all for reviewers)
    query = {"status": {"$ne": "DRAFT"}}
    if status_filter:
        query["status"] = status_filter
    items = list(db.permission_requests.find(query, {"_id": 0}).sort("updated_at", -1))
    return {"requests": [_enrich_request(db, item) for item in items]}


@router.get("")
def list_requests_for_staff(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    assigned_to_me: bool = Query(default=False),
    category: Optional[str] = Query(default=None),
    current_user: dict = Depends(require_roles(APPROVER_ROLES)),
    db: Database = Depends(get_db),
):
    query: dict = {"status": {"$ne": "DRAFT"}}
    if status_filter:
        query["status"] = status_filter
    if category:
        query["category"] = category
    if assigned_to_me:
        query["assigned_role"] = current_user["role"]
    items = list(db.permission_requests.find(query, {"_id": 0}).sort("updated_at", -1))
    return {"requests": [_enrich_request(db, item) for item in items]}


@router.get("/{app_id}")
def get_request_detail(
    app_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    req_doc = db.permission_requests.find_one({"app_id": app_id}, {"_id": 0})
    if not req_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Permission request not found.")
    if current_user["role"] == "student" and req_doc["student_id"] != current_user["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Students can only access their own permission applications.",
        )
    return _enrich_request(db, req_doc)


@router.put("/{app_id}")
def update_request(
    app_id: str,
    payload: UpdatePermissionRequest,
    current_user: dict = Depends(require_roles(["student"])),
    db: Database = Depends(get_db),
):
    req_doc = db.permission_requests.find_one({"app_id": app_id})
    if not req_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Permission request not found.")
    if req_doc["student_id"] != current_user["user_id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not own this application.")
    if req_doc.get("locked") or req_doc["status"] in TERMINAL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This request is locked and cannot be edited.",
        )
    if req_doc["status"] not in EDITABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Cannot edit request while status is '{req_doc['status']}'.",
        )

    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    if "start_time" in updates or "end_time" in updates:
        st = updates.get("start_time", req_doc["start_time"])
        et = updates.get("end_time", req_doc["end_time"])
        updates["time_slot"] = f"{st} - {et}"
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()

    db.permission_requests.update_one({"app_id": app_id}, {"$set": updates})
    append_audit_log(
        db,
        app_id=app_id,
        actor_id=current_user["user_id"],
        action="APPLICATION_UPDATED",
        details=f"Updated fields: {', '.join(updates.keys())}",
    )
    updated = db.permission_requests.find_one({"app_id": app_id}, {"_id": 0})
    return _enrich_request(db, updated)


@router.post("/{app_id}/upload", status_code=status.HTTP_201_CREATED)
async def upload_supporting_document(
    app_id: str,
    file: UploadFile = File(...),
    current_user: dict = Depends(require_roles(["student"])),
    db: Database = Depends(get_db),
):
    req_doc = db.permission_requests.find_one({"app_id": app_id})
    if not req_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Permission request not found.")
    if req_doc["student_id"] != current_user["user_id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only upload documents to your own request.")
    if req_doc.get("locked") or req_doc["status"] in TERMINAL_STATUSES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot upload documents to a locked request.")

    content = await file.read()
    try:
        doc_record = store_and_verify_document(
            db,
            app_id=app_id,
            student_id=current_user["user_id"],
            filename=file.filename or "document.pdf",
            content_type=file.content_type or "",
            content=content,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return {
        "document": doc_record,
        "duplicate_detected": bool(doc_record.get("duplicate_warning")),
        "warning": doc_record.get("duplicate_warning"),
    }


@router.get("/{app_id}/documents/{document_id}/file")
def download_document_file(
    app_id: str,
    document_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    req_doc = db.permission_requests.find_one({"app_id": app_id}, {"_id": 0})
    if not req_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Permission request not found.")
    if current_user["role"] == "student" and req_doc["student_id"] != current_user["user_id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    doc = db.uploaded_documents.find_one({"document_id": document_id, "app_id": app_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    upload_dir = Path(get_settings().UPLOAD_DIR).resolve()
    target = (upload_dir / doc["storage_reference"]).resolve()
    if upload_dir not in target.parents or not target.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored file not found.")

    return FileResponse(path=str(target), filename=doc["filename"], media_type=doc.get("content_type"))


@router.post("/{app_id}/documents/{document_id}/review")
def review_document(
    app_id: str,
    document_id: str,
    payload: DocumentReviewPayload,
    current_user: dict = Depends(require_roles(APPROVER_ROLES)),
    db: Database = Depends(get_db),
):
    doc = db.uploaded_documents.find_one({"document_id": document_id, "app_id": app_id})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    db.uploaded_documents.update_one(
        {"document_id": document_id},
        {
            "$set": {
                "verification_status": payload.verification_status,
                "reviewer_notes": (payload.reviewer_notes or "").strip(),
            }
        },
    )
    append_audit_log(
        db,
        app_id=app_id,
        actor_id=current_user["user_id"],
        action="DOCUMENT_VERIFIED",
        details=f"Doc {document_id} -> {payload.verification_status}. {payload.reviewer_notes or ''}",
    )
    create_notification(
        db,
        user_id=doc["student_id"],
        app_id=app_id,
        title="Document Verification Updated",
        message=f"Document '{doc['filename']}' on {app_id} marked as {payload.verification_status}.",
        notif_type="info",
    )
    updated = db.uploaded_documents.find_one({"document_id": document_id}, {"_id": 0})
    return {"document": updated}


@router.post("/{app_id}/action")
def execute_request_action(
    app_id: str,
    payload: RequestActionPayload,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    updated_req = perform_workflow_action(
        db,
        app_id=app_id,
        actor=current_user,
        action=payload.action,
        comments=payload.comments or "",
    )
    return _enrich_request(db, updated_req)


@router.get("/{app_id}/status")
def get_request_status(
    app_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    req_doc = db.permission_requests.find_one({"app_id": app_id}, {"_id": 0})
    if not req_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Permission request not found.")
    if current_user["role"] == "student" and req_doc["student_id"] != current_user["user_id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    actions = list(db.approval_actions.find({"app_id": app_id}, {"_id": 0}).sort("timestamp", 1))
    pass_exists = db.digital_passes.find_one({"app_id": app_id}, {"_id": 0, "secret_reference": 0})
    return {
        "app_id": app_id,
        "status": req_doc["status"],
        "locked": req_doc["locked"],
        "current_stage": req_doc["current_stage"],
        "assigned_role": req_doc.get("assigned_role"),
        "stages": req_doc.get("workflow_stages", []),
        "actions": actions,
        "pass_generated": pass_exists is not None,
        "digital_pass": pass_exists,
    }
