from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import secrets
from typing import Optional
import uuid
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, EmailStr, Field
from pymongo.database import Database

from auth import hash_password, require_roles, sanitize_user
from database import get_db
from schemas.auth_schema import CreateStaffInvitationRequest, CreateStaffUserRequest, UpdateUserStatusRequest
from schemas.workflow_schema import WorkflowCreateRequest, WorkflowUpdateRequest
from services.attendance_adapter import evaluate_eligibility, import_attendance_csv
from services.crypto_service import append_audit_log, compute_sha256_text
from services.email_service import get_email_delivery_status, send_email
from services.workflow_engine import APPROVED_PASS_STATUSES, ensure_default_workflows

router = APIRouter(prefix="/admin", tags=["Administration & Analytics"])


class PolicyUpdateRequest(BaseModel):
    min_attendance_pct: Optional[float] = Field(default=None, ge=75.0, le=95.0)
    one_time_pass_default: Optional[bool] = None
    allow_entry_exit_tracking: Optional[bool] = None
    qr_token_ttl_seconds: Optional[int] = Field(default=None, ge=30, le=600)


@router.get("/dashboard")
def get_admin_dashboard(
    department: Optional[str] = Query(default=None),
    year: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    current_user: dict = Depends(require_roles(["hod", "admin"])),
    db: Database = Depends(get_db),
):
    student_query: dict = {"role": "student"}
    if department:
        student_query["department"] = department
    if year:
        student_query["year"] = year
    students = list(db.users.find(student_query, {"_id": 0, "password_hash": 0}))
    student_map = {s["user_id"]: s for s in students}
    faculty_count = db.users.count_documents({"role": {"$in": ["faculty", "coordinator"]}})
    hod_count = db.users.count_documents({"role": "hod"})
    guard_count = db.users.count_documents({"role": {"$in": ["guard", "verifier"]}})

    req_query: dict = {"status": {"$ne": "DRAFT"}}
    if category:
        req_query["category"] = category
    if status_filter:
        req_query["status"] = status_filter
    if date_from or date_to:
        date_cond: dict = {}
        if date_from:
            date_cond["$gte"] = date_from
        if date_to:
            date_cond["$lte"] = date_to
        req_query["date"] = date_cond

    all_reqs = list(db.permission_requests.find(req_query, {"_id": 0}))
    if department or year:
        all_reqs = [r for r in all_reqs if r["student_id"] in student_map]

    total_apps = len(all_reqs)
    pending_statuses = {"SUBMITTED", "UNDER_REVIEW", "RESUBMITTED", "INFO_REQUESTED"}
    pending_apps = sum(1 for r in all_reqs if r["status"] in pending_statuses)
    approved_apps = sum(1 for r in all_reqs if r["status"] in APPROVED_PASS_STATUSES)
    rejected_apps = sum(1 for r in all_reqs if r["status"] == "REJECTED")

    eligible_count = 0
    below_75_count = 0
    for s in students:
        elig = evaluate_eligibility(db, s["user_id"])
        if elig["eligible"]:
            eligible_count += 1
        else:
            below_75_count += 1

    docs = list(db.uploaded_documents.find({}, {"_id": 0}))
    duplicate_alerts = sum(1 for d in docs if d.get("duplicate_warning"))
    doc_status_counts = Counter(d.get("verification_status", "Uploaded") for d in docs)

    approval_durations = []
    for r in all_reqs:
        if r["status"] in APPROVED_PASS_STATUSES:
            try:
                c_dt = datetime.fromisoformat(r["created_at"])
                u_dt = datetime.fromisoformat(r["updated_at"])
                approval_durations.append(max(0.1, (u_dt - c_dt).total_seconds() / 3600.0))
            except Exception:
                pass
    avg_approval_hours = round(sum(approval_durations) / len(approval_durations), 2) if approval_durations else 0.0

    daily_counter: dict[str, int] = defaultdict(int)
    monthly_counter: dict[str, int] = defaultdict(int)
    category_counter: dict[str, int] = defaultdict(int)
    status_counter: dict[str, int] = defaultdict(int)

    for r in all_reqs:
        d_str = r.get("date") or r.get("created_at", "")[:10]
        daily_counter[d_str] += 1
        monthly_counter[d_str[:7]] += 1
        category_counter[r.get("category", "Other")] += 1
        status_counter[r.get("status", "SUBMITTED")] += 1

    return {
        "kpis": {
            "total_students": len(students),
            "total_faculty": faculty_count,
            "total_hods": hod_count,
            "total_verifiers": guard_count,
            "total_applications": total_apps,
            "pending_applications": pending_apps,
            "approved_applications": approved_apps,
            "rejected_applications": rejected_apps,
            "students_below_75": below_75_count,
            "students_eligible": eligible_count,
            "duplicate_document_alerts": duplicate_alerts,
            "average_approval_hours": avg_approval_hours,
        },
        "charts": {
            "daily_requests": [{"date": k, "count": daily_counter[k]} for k in sorted(daily_counter.keys())[-14:]],
            "monthly_requests": [{"month": k, "count": monthly_counter[k]} for k in sorted(monthly_counter.keys())],
            "approved_vs_rejected": [
                {"name": "Approved", "value": approved_apps},
                {"name": "Rejected", "value": rejected_apps},
                {"name": "Pending", "value": pending_apps},
            ],
            "category_distribution": [{"category": k, "count": v} for k, v in category_counter.items()],
            "attendance_distribution": [
                {"name": "Eligible (>=75%)", "value": eligible_count},
                {"name": "Below 75%", "value": below_75_count},
            ],
            "document_verification_stats": [{"status": k, "count": v} for k, v in doc_status_counts.items()],
            "status_distribution": [{"status": k, "count": v} for k, v in status_counter.items()],
        },
        "recent_duplicate_documents": [d for d in docs if d.get("duplicate_warning")][:10],
    }


@router.get("/users")
def list_users(
    role: Optional[str] = Query(default=None),
    department: Optional[str] = Query(default=None),
    current_user: dict = Depends(require_roles(["hod", "admin"])),
    db: Database = Depends(get_db),
):
    query: dict = {}
    if role:
        query["role"] = role
    if department:
        query["department"] = department
    users = list(db.users.find(query, {"_id": 0, "password_hash": 0}).sort("created_at", -1))
    for u in users:
        if u.get("role") == "student":
            u["eligibility"] = evaluate_eligibility(db, u["user_id"])
    return {"users": users}


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user_by_admin(
    payload: CreateStaffUserRequest,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Database = Depends(get_db),
):
    email_lower = payload.email.lower().strip()
    if db.users.find_one({"email": email_lower}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered.")

    reg = payload.registration_number
    emp = payload.employee_id.strip().upper() if payload.employee_id else None
    if reg and db.users.find_one({"$or": [{"registration_number": reg}, {"roll_number": reg}]}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Registration number already exists.")
    if emp and db.users.find_one({"employee_id": emp}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Employee ID already exists.")

    now_iso = datetime.now(timezone.utc).isoformat()
    prefix = "STU" if payload.role == "student" else payload.role[:3].upper()
    user_id = f"{prefix}-{uuid.uuid4().hex[:8].upper()}"

    doc = {
        "user_id": user_id,
        "full_name": payload.full_name,
        "name": payload.name,
        "email": email_lower,
        "registration_number": reg,
        "roll_number": reg,
        "employee_id": emp or (None if payload.role == "student" else f"EMP-{uuid.uuid4().hex[:5].upper()}"),
        "password_hash": hash_password(payload.password),
        "role": payload.role,
        "department": payload.department.strip(),
        "designation": payload.designation,
        "phone_number": payload.phone_number,
        "year": payload.year,
        "semester": payload.semester,
        "email_verified": True,
        "account_status": "active",
        "created_at": now_iso,
        "updated_at": now_iso,
        "last_login": None,
    }
    db.users.insert_one(doc)
    if payload.role == "student":
        db.attendance_records.update_one(
            {"student_id": user_id},
            {
                "$setOnInsert": {
                    "student_id": user_id,
                    "attendance_pct": 0.0,
                    "present_days": 0,
                    "total_days": 0,
                    "monthly_quota_used": 0,
                    "subjects": [],
                    "last_synced_at": now_iso,
                    "source": "Admin Provisioned Student Record",
                }
            },
            upsert=True,
        )

    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=current_user["user_id"],
        action="ADMIN_USER_CREATED",
        details=f"Created {payload.role} user {user_id} ({email_lower})",
    )
    return {"user": sanitize_user(doc)}


@router.patch("/users/{user_id}/status")
def update_user_status(
    user_id: str,
    payload: UpdateUserStatusRequest,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Database = Depends(get_db),
):
    user = db.users.find_one({"user_id": user_id})
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    now_iso = datetime.now(timezone.utc).isoformat()
    db.users.update_one(
        {"user_id": user_id},
        {"$set": {"account_status": payload.account_status, "updated_at": now_iso}},
    )
    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=current_user["user_id"],
        action="ADMIN_USER_STATUS_CHANGED",
        details=f"User {user_id} -> {payload.account_status}",
    )
    updated = db.users.find_one({"user_id": user_id}, {"_id": 0, "password_hash": 0})
    return {"user": sanitize_user(updated)}


@router.post("/invitations", status_code=status.HTTP_201_CREATED)
def create_staff_invitation(
    payload: CreateStaffInvitationRequest,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Database = Depends(get_db),
):
    """Issue a single-use administrator invitation code for controlled staff sign-up."""
    raw_code = f"PT-INV-{secrets.token_hex(4).upper()}"
    now = datetime.now(timezone.utc)
    inv_doc = {
        "invitation_id": f"INV-{uuid.uuid4().hex[:8].upper()}",
        "code_hash": compute_sha256_text(raw_code),
        "code_preview": f"{raw_code[:10]}...",
        "role": payload.role,
        "department": payload.department.strip(),
        "designation": payload.designation,
        "bound_email": payload.bound_email.lower() if payload.bound_email else None,
        "used": False,
        "created_by": current_user["user_id"],
        "created_at": now.isoformat(),
        "expires_at": now + timedelta(hours=payload.expires_hours),
    }
    db.staff_invitations.insert_one(inv_doc)
    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=current_user["user_id"],
        action="STAFF_INVITATION_ISSUED",
        details=f"Issued {payload.role} invitation {inv_doc['invitation_id']}",
    )
    inv_doc.pop("_id", None)
    inv_doc.pop("code_hash", None)
    inv_doc["invitation_code"] = raw_code
    return {"invitation": inv_doc}


@router.get("/invitations")
def list_staff_invitations(
    current_user: dict = Depends(require_roles(["admin"])),
    db: Database = Depends(get_db),
):
    items = list(db.staff_invitations.find({}, {"_id": 0, "code_hash": 0}).sort("created_at", -1).limit(50))
    return {"invitations": items}


@router.get("/policies")
def get_policies(
    current_user: dict = Depends(require_roles(["hod", "admin"])),
    db: Database = Depends(get_db),
):
    ensure_default_workflows(db)
    policy = db.policies.find_one({"policy_id": "GLOBAL"}, {"_id": 0})
    return {"policy": policy}


@router.put("/policies")
def update_policies(
    payload: PolicyUpdateRequest,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Database = Depends(get_db),
):
    ensure_default_workflows(db)
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    db.policies.update_one({"policy_id": "GLOBAL"}, {"$set": updates})
    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=current_user["user_id"],
        action="POLICY_UPDATED",
        details=f"Updated policies: {list(updates.keys())}",
    )
    return {"policy": db.policies.find_one({"policy_id": "GLOBAL"}, {"_id": 0})}


@router.get("/workflows")
def get_workflows(
    current_user: dict = Depends(require_roles(["hod", "admin"])),
    db: Database = Depends(get_db),
):
    ensure_default_workflows(db)
    items = list(db.workflows.find({}, {"_id": 0}).sort("category", 1))
    return {"workflows": items}


@router.post("/workflows", status_code=status.HTTP_201_CREATED)
def create_workflow(
    payload: WorkflowCreateRequest,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Database = Depends(get_db),
):
    if db.workflows.find_one({"category": payload.category.strip()}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A workflow for this category already exists.")

    wf_doc = {
        "workflow_id": f"WF-{uuid.uuid4().hex[:8].upper()}",
        "category": payload.category.strip(),
        "stages": [s.strip() for s in payload.stages],
        "assigned_roles": [r.strip() for r in payload.assigned_roles],
        "requires_document": payload.requires_document,
        "one_time_pass": payload.one_time_pass,
        "created_by": current_user["user_id"],
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    db.workflows.insert_one(wf_doc)
    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=current_user["user_id"],
        action="WORKFLOW_CREATED",
        details=f"Category={wf_doc['category']} Roles={wf_doc['assigned_roles']}",
    )
    wf_doc.pop("_id", None)
    return {"workflow": wf_doc}


@router.put("/workflows/{workflow_id}")
def update_workflow(
    workflow_id: str,
    payload: WorkflowUpdateRequest,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Database = Depends(get_db),
):
    wf = db.workflows.find_one({"workflow_id": workflow_id})
    if not wf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found.")

    stages = payload.stages if payload.stages is not None else wf["stages"]
    roles = payload.assigned_roles if payload.assigned_roles is not None else wf["assigned_roles"]
    if len(stages) != len(roles) or len(stages) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="stages and assigned_roles must be non-empty and equal in length.",
        )

    updates = {
        "stages": [s.strip() for s in stages],
        "assigned_roles": [r.strip() for r in roles],
        "requires_document": payload.requires_document if payload.requires_document is not None else wf.get("requires_document", True),
        "one_time_pass": payload.one_time_pass if payload.one_time_pass is not None else wf.get("one_time_pass", True),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    db.workflows.update_one({"workflow_id": workflow_id}, {"$set": updates})
    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=current_user["user_id"],
        action="WORKFLOW_UPDATED",
        details=f"Workflow {workflow_id} updated roles={updates['assigned_roles']}",
    )
    updated = db.workflows.find_one({"workflow_id": workflow_id}, {"_id": 0})
    return {"workflow": updated}


@router.post("/attendance/sync")
async def admin_sync_attendance(
    file: Optional[UploadFile] = File(default=None),
    current_user: dict = Depends(require_roles(["admin"])),
    db: Database = Depends(get_db),
):
    if file is not None:
        csv_bytes = await file.read()
        try:
            return import_attendance_csv(db, csv_bytes, actor_id=current_user["user_id"])
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    now_iso = datetime.now(timezone.utc).isoformat()
    res = db.attendance_records.update_many({}, {"$set": {"last_synced_at": now_iso}})
    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=current_user["user_id"],
        action="ERP_ATTENDANCE_SYNC",
        details=f"Refreshed simulated ERP adapter timestamp across {res.modified_count} records.",
    )
    return {
        "message": "Simulated ERP attendance sync completed (API-ready adapter).",
        "records_refreshed": res.modified_count,
        "synced_at": now_iso,
        "note": "Simulated ERP Data — API-ready integration.",
    }


@router.get("/attendance/overview")
def admin_attendance_overview(
    current_user: dict = Depends(require_roles(["hod", "admin"])),
    db: Database = Depends(get_db),
):
    students = list(db.users.find({"role": "student"}, {"_id": 0, "password_hash": 0}))
    items = [ {**sanitize_user(s), "attendance": evaluate_eligibility(db, s["user_id"])} for s in students ]
    return {"students": items}


class EmailTestRequest(BaseModel):
    to_email: EmailStr


@router.post("/email/test")
def admin_test_email_delivery(
    payload: EmailTestRequest,
    current_user: dict = Depends(require_roles(["admin"])),
    db: Database = Depends(get_db),
):
    """Verify configured SMTP / Resend / Brevo credentials by sending a real test email."""
    result = send_email(
        payload.to_email.lower().strip(),
        "Permission Track — Live Email Delivery Test",
        "Your Permission Track server successfully dispatched this live email verification test.",
    )
    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=current_user["user_id"],
        action="ADMIN_EMAIL_DELIVERY_TEST",
        details=f"Sent={result.get('sent')} Status={result.get('status')}",
    )
    if not result.get("sent"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=result.get("detail") or "Email provider not configured or failed.",
        )
    return {
        "sent": True,
        "provider": result.get("provider"),
        "message": result.get("detail"),
        "status": get_email_delivery_status(),
    }
