from datetime import datetime, timedelta, timezone
import uuid
from fastapi import HTTPException, status
from pymongo import ReturnDocument
from pymongo.database import Database

from services.attendance_adapter import evaluate_eligibility
from services.crypto_service import (
    append_audit_log,
    generate_totp_secret,
    protect_totp_secret,
)
from services.notification_service import create_notification

DEFAULT_WORKFLOWS = [
    {
        "workflow_id": "WF-EVENTS",
        "category": "Events and Hackathons",
        "stages": ["Coordinator Review", "HOD Review", "Admin Final Approval"],
        "assigned_roles": ["faculty", "hod", "admin"],
        "requires_document": True,
        "one_time_pass": True,
    },
    {
        "workflow_id": "WF-LAB",
        "category": "Lab Access",
        "stages": ["Coordinator Review", "HOD Approval"],
        "assigned_roles": ["faculty", "hod"],
        "requires_document": True,
        "one_time_pass": True,
    },
    {
        "workflow_id": "WF-EQUIPMENT",
        "category": "Equipment Requests",
        "stages": ["Coordinator Review", "HOD Approval"],
        "assigned_roles": ["faculty", "hod"],
        "requires_document": True,
        "one_time_pass": True,
    },
    {
        "workflow_id": "WF-SPORTS",
        "category": "Sports Activities",
        "stages": ["Sports Coordinator Review", "HOD Approval"],
        "assigned_roles": ["coordinator", "hod"],
        "requires_document": True,
        "one_time_pass": True,
    },
    {
        "workflow_id": "WF-NSS",
        "category": "NSS / Student Activities",
        "stages": ["Coordinator Review", "HOD Approval"],
        "assigned_roles": ["faculty", "hod"],
        "requires_document": True,
        "one_time_pass": True,
    },
    {
        "workflow_id": "WF-MEDICAL",
        "category": "Medical Reasons",
        "stages": ["Faculty Review", "Admin Approval"],
        "assigned_roles": ["faculty", "admin"],
        "requires_document": True,
        "one_time_pass": True,
    },
    {
        "workflow_id": "WF-ACADEMIC",
        "category": "Academic Activities",
        "stages": ["Coordinator Review", "HOD Approval"],
        "assigned_roles": ["faculty", "hod"],
        "requires_document": True,
        "one_time_pass": True,
    },
    {
        "workflow_id": "WF-PERSONAL",
        "category": "Personal Reasons",
        "stages": ["Faculty Review", "HOD Approval"],
        "assigned_roles": ["faculty", "hod"],
        "requires_document": False,
        "one_time_pass": True,
    },
    {
        "workflow_id": "WF-OTHER",
        "category": "Other",
        "stages": ["Faculty Review", "HOD Approval"],
        "assigned_roles": ["faculty", "hod"],
        "requires_document": False,
        "one_time_pass": True,
    },
]

EDITABLE_STATUSES = {"DRAFT", "INFO_REQUESTED"}
ACTIVE_REVIEW_STATUSES = {"SUBMITTED", "UNDER_REVIEW", "RESUBMITTED"}
APPROVED_PASS_STATUSES = {"APPROVED", "APPROVED_LOCKED", "CHECKED_IN", "CHECKED_OUT", "CLOSED"}
TERMINAL_STATUSES = {"APPROVED", "APPROVED_LOCKED", "REJECTED", "CANCELLED", "CHECKED_IN", "CHECKED_OUT", "CLOSED"}


def ensure_default_workflows(db: Database, created_by: str = "SYSTEM") -> None:
    """Populate default permission category workflows and institutional policy if absent."""
    now_iso = datetime.now(timezone.utc).isoformat()
    for wf in DEFAULT_WORKFLOWS:
        db.workflows.update_one(
            {"category": wf["category"]},
            {
                "$setOnInsert": {
                    **wf,
                    "created_by": created_by,
                    "updated_at": now_iso,
                }
            },
            upsert=True,
        )
    db.policies.update_one(
        {"policy_id": "GLOBAL"},
        {
            "$setOnInsert": {
                "policy_id": "GLOBAL",
                "min_attendance_pct": 75.0,
                "one_time_pass_default": True,
                "allow_entry_exit_tracking": True,
                "qr_token_ttl_seconds": 120,
                "updated_at": now_iso,
            }
        },
        upsert=True,
    )


def generate_next_app_id(db: Database) -> str:
    """Generate sequential unique Application IDs like PT-2026-0001."""
    year = datetime.now(timezone.utc).year
    counter_doc = db.counters.find_one_and_update(
        {"_id": f"app_id_{year}"},
        {"$inc": {"seq": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    seq = int(counter_doc["seq"])
    return f"PT-{year}-{seq:04d}"


def get_workflow_for_category(db: Database, category: str) -> dict:
    ensure_default_workflows(db)
    wf = db.workflows.find_one({"category": category}, {"_id": 0})
    if wf:
        return wf
    other = db.workflows.find_one({"category": "Other"}, {"_id": 0})
    if other:
        return other
    return DEFAULT_WORKFLOWS[-1]


def _build_stage_entries(wf: dict) -> list[dict]:
    return [
        {
            "index": idx,
            "stage_name": label,
            "role": role,
            "status": "PENDING",
            "actor_name": None,
            "timestamp": None,
            "comments": "",
        }
        for idx, (label, role) in enumerate(zip(wf["stages"], wf["assigned_roles"]))
    ]


def _issue_digital_pass(db: Database, req_doc: dict, one_time_use: bool = True) -> dict:
    """Create a cryptographically backed rotating TOTP & signed QR digital pass on final approval."""
    existing = db.digital_passes.find_one({"app_id": req_doc["app_id"]}, {"_id": 0})
    if existing:
        return existing

    raw_secret = generate_totp_secret()
    secret_ref = protect_totp_secret(raw_secret)
    now = datetime.now(timezone.utc)

    try:
        dt_end = datetime.fromisoformat(f"{req_doc['date']}T{req_doc['end_time']}:00+00:00")
        if dt_end <= now:
            dt_end = now + timedelta(hours=24)
        else:
            dt_end = dt_end + timedelta(hours=4)
    except Exception:
        dt_end = now + timedelta(hours=48)

    pass_doc = {
        "pass_id": f"PASS-{uuid.uuid4().hex[:10].upper()}",
        "app_id": req_doc["app_id"],
        "student_id": req_doc["student_id"],
        "qr_reference": f"QRREF-{uuid.uuid4().hex[:12].upper()}",
        "allowed_date": req_doc["date"],
        "allowed_time_slot": req_doc["time_slot"],
        "allowed_venue": req_doc["venue"],
        "secret_reference": secret_ref,
        "one_time_use": one_time_use,
        "used": False,
        "used_at": None,
        "checked_in_at": None,
        "checked_out_at": None,
        "last_used_step": None,
        "valid_from": now.isoformat(),
        "expiry": dt_end.isoformat(),
        "status": "ACTIVE",
        "created_at": now.isoformat(),
    }
    db.digital_passes.insert_one(pass_doc)

    append_audit_log(
        db,
        app_id=req_doc["app_id"],
        actor_id="SYSTEM",
        action="DIGITAL_PASS_GENERATED",
        details=f"Issued pass {pass_doc['pass_id']} (HMAC-SHA256 TOTP + signed QR, one_time={one_time_use}).",
    )
    create_notification(
        db,
        user_id=req_doc["student_id"],
        app_id=req_doc["app_id"],
        title="Digital Permission Pass Ready",
        message=f"Application {req_doc['app_id']} is approved! Your QR code and 6-digit TOTP pass are active.",
        notif_type="success",
    )
    pass_doc.pop("_id", None)
    return pass_doc


def create_permission_request(db: Database, student: dict, payload: dict) -> dict:
    """Create a permission request as DRAFT or SUBMITTED (enforcing 75% gatekeeper and doc rules)."""
    wf = get_workflow_for_category(db, payload["category"])
    submit_now = bool(payload.get("submit", True))
    doc_ids = list(dict.fromkeys(payload.get("document_ids") or []))

    if submit_now:
        elig = evaluate_eligibility(db, student["user_id"])
        if not elig["eligible"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=elig["warning"])
        if wf.get("requires_document", True) and not doc_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"A supporting document is mandatory for '{payload['category']}'. Save as draft, upload your proof, and submit.",
            )

    app_id = generate_next_app_id(db)
    now_iso = datetime.now(timezone.utc).isoformat()
    stages = _build_stage_entries(wf)
    first_role = stages[0]["role"] if stages else "faculty"
    first_stage = stages[0]["stage_name"] if stages else "Review"
    student_name = student.get("full_name") or student.get("name") or "Student"

    req_doc = {
        "app_id": app_id,
        "student_id": student["user_id"],
        "category": payload["category"],
        "venue": payload["venue"].strip(),
        "date": payload["date"].strip(),
        "start_time": payload["start_time"].strip(),
        "end_time": payload["end_time"].strip(),
        "time_slot": f"{payload['start_time'].strip()} - {payload['end_time'].strip()}",
        "short_reason": payload["short_reason"].strip(),
        "detailed_description": payload["detailed_description"].strip(),
        "additional_info": (payload.get("additional_info") or "").strip(),
        "document_ids": doc_ids,
        "workflow_id": wf["workflow_id"],
        "workflow_stages": stages,
        "current_stage_index": 0,
        "current_stage": first_stage if submit_now else "Draft",
        "assigned_role": first_role if submit_now else None,
        "status": "SUBMITTED" if submit_now else "DRAFT",
        "locked": False,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    db.permission_requests.insert_one(req_doc)

    if doc_ids:
        db.uploaded_documents.update_many(
            {"document_id": {"$in": doc_ids}, "student_id": student["user_id"]},
            {"$set": {"app_id": app_id}},
        )

    append_audit_log(
        db,
        app_id=app_id,
        actor_id=student["user_id"],
        action="APPLICATION_SUBMITTED" if submit_now else "APPLICATION_DRAFT_CREATED",
        details=f"Category={payload['category']} Venue={payload['venue']} Date={payload['date']}",
    )

    if submit_now:
        create_notification(
            db,
            user_id=student["user_id"],
            app_id=app_id,
            title="Permission Request Submitted",
            message=f"Application {app_id} submitted and routed to {first_stage}.",
            notif_type="info",
        )
        create_notification(
            db,
            target_role=first_role,
            app_id=app_id,
            title="New Permission Assigned",
            message=f"Application {app_id} from {student_name} awaits {first_stage}.",
            notif_type="info",
        )

    req_doc.pop("_id", None)
    return req_doc


def _record_approval_action(
    db: Database,
    *,
    app_id: str,
    actor: dict,
    action: str,
    comments: str,
    stage: str,
) -> dict:
    actor_name = actor.get("full_name") or actor.get("name") or actor["user_id"]
    action_doc = {
        "action_id": f"ACT-{uuid.uuid4().hex[:12].upper()}",
        "app_id": app_id,
        "actor_id": actor["user_id"],
        "actor_name": actor_name,
        "actor_role": actor["role"],
        "action": action,
        "comments": comments,
        "stage": stage,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    db.approval_actions.insert_one(action_doc)
    action_doc.pop("_id", None)
    return action_doc


def perform_workflow_action(
    db: Database,
    *,
    app_id: str,
    actor: dict,
    action: str,
    comments: str = "",
) -> dict:
    """Execute an atomic FSM transition with role checks, 75% attendance checks, and audit logging."""
    req_doc = db.permission_requests.find_one({"app_id": app_id})
    if not req_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Permission request not found.")

    if req_doc.get("locked") or req_doc["status"] in TERMINAL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Request {app_id} is locked ({req_doc['status']}) and cannot be modified.",
        )

    comments_clean = (comments or "").strip()
    now_iso = datetime.now(timezone.utc).isoformat()
    current_status = req_doc["status"]
    stages = req_doc.get("workflow_stages", [])
    idx = int(req_doc.get("current_stage_index", 0))
    wf = get_workflow_for_category(db, req_doc["category"])
    actor_name = actor.get("full_name") or actor.get("name") or actor["user_id"]

    # --- STUDENT ACTIONS ---
    if action in {"SUBMIT", "RESUBMIT", "CANCEL"}:
        if actor["role"] != "student" or actor["user_id"] != req_doc["student_id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the owning student can perform this action.",
            )

        if action == "CANCEL":
            res = db.permission_requests.find_one_and_update(
                {"app_id": app_id, "status": current_status, "locked": False},
                {"$set": {"status": "CANCELLED", "locked": True, "assigned_role": None, "updated_at": now_iso}},
                return_document=ReturnDocument.AFTER,
            )
            if not res:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent modification conflict.")
            _record_approval_action(db, app_id=app_id, actor=actor, action="CANCEL", comments=comments_clean, stage=req_doc["current_stage"])
            append_audit_log(db, app_id=app_id, actor_id=actor["user_id"], action="APPLICATION_CANCELLED", details=comments_clean)
            res.pop("_id", None)
            return res

        if action == "SUBMIT":
            if current_status != "DRAFT":
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only DRAFT requests can be submitted.")
            elig = evaluate_eligibility(db, actor["user_id"])
            if not elig["eligible"]:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=elig["warning"])
            if wf.get("requires_document", True) and not req_doc.get("document_ids"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Supporting document is required before submitting '{req_doc['category']}'.",
                )
            first_stage = stages[0]["stage_name"] if stages else "Review"
            first_role = stages[0]["role"] if stages else "faculty"
            res = db.permission_requests.find_one_and_update(
                {"app_id": app_id, "status": "DRAFT", "locked": False},
                {
                    "$set": {
                        "status": "SUBMITTED",
                        "current_stage_index": 0,
                        "current_stage": first_stage,
                        "assigned_role": first_role,
                        "updated_at": now_iso,
                    }
                },
                return_document=ReturnDocument.AFTER,
            )
            if not res:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent modification conflict.")
            _record_approval_action(db, app_id=app_id, actor=actor, action="SUBMIT", comments=comments_clean, stage=first_stage)
            append_audit_log(db, app_id=app_id, actor_id=actor["user_id"], action="APPLICATION_SUBMITTED", details=f"Routed to {first_stage}")
            create_notification(
                db,
                target_role=first_role,
                app_id=app_id,
                title="New Application Awaiting Review",
                message=f"Application {app_id} from {actor_name} is ready for {first_stage}.",
                notif_type="info",
            )
            res.pop("_id", None)
            return res

        if action == "RESUBMIT":
            if current_status != "INFO_REQUESTED":
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only INFO_REQUESTED applications can be resubmitted.")
            elig = evaluate_eligibility(db, actor["user_id"])
            if not elig["eligible"]:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=elig["warning"])
            assigned_role = stages[idx]["role"] if idx < len(stages) else "faculty"
            stage_name = stages[idx]["stage_name"] if idx < len(stages) else req_doc["current_stage"]
            res = db.permission_requests.find_one_and_update(
                {"app_id": app_id, "status": "INFO_REQUESTED", "locked": False},
                {"$set": {"status": "RESUBMITTED", "assigned_role": assigned_role, "updated_at": now_iso}},
                return_document=ReturnDocument.AFTER,
            )
            if not res:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent modification conflict.")
            _record_approval_action(db, app_id=app_id, actor=actor, action="RESUBMIT", comments=comments_clean, stage=stage_name)
            append_audit_log(db, app_id=app_id, actor_id=actor["user_id"], action="APPLICATION_RESUBMITTED", details=comments_clean)
            create_notification(
                db,
                target_role=assigned_role,
                app_id=app_id,
                title="Student Resubmitted Information",
                message=f"Application {app_id} updated by {actor_name} for {stage_name}.",
                notif_type="info",
            )
            res.pop("_id", None)
            return res

    # --- APPROVER ACTIONS ---
    if current_status not in ACTIVE_REVIEW_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot perform '{action}' when request status is '{current_status}'.",
        )

    expected_role = req_doc.get("assigned_role")
    if not expected_role or actor["role"] != expected_role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Unauthorized approval attempt: current stage requires role '{expected_role}', not '{actor['role']}'.",
        )

    current_stage_name = stages[idx]["stage_name"] if idx < len(stages) else req_doc["current_stage"]

    if action == "REJECT":
        if not comments_clean:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A written rejection reason is mandatory when rejecting a request.",
            )
        if idx < len(stages):
            stages[idx]["status"] = "REJECTED"
            stages[idx]["actor_name"] = actor_name
            stages[idx]["timestamp"] = now_iso
            stages[idx]["comments"] = comments_clean
        res = db.permission_requests.find_one_and_update(
            {"app_id": app_id, "status": current_status, "current_stage_index": idx, "locked": False},
            {
                "$set": {
                    "status": "REJECTED",
                    "locked": True,
                    "assigned_role": None,
                    "workflow_stages": stages,
                    "updated_at": now_iso,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if not res:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Request state changed concurrently.")
        _record_approval_action(db, app_id=app_id, actor=actor, action="REJECT", comments=comments_clean, stage=current_stage_name)
        append_audit_log(db, app_id=app_id, actor_id=actor["user_id"], action="APPLICATION_REJECTED", details=comments_clean)
        create_notification(
            db,
            user_id=req_doc["student_id"],
            app_id=app_id,
            title="Permission Request Rejected",
            message=f"Application {app_id} was rejected at {current_stage_name}: {comments_clean}",
            notif_type="error",
        )
        res.pop("_id", None)
        return res

    if action == "REQUEST_INFO":
        if not comments_clean:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please specify what additional information is required from the student.",
            )
        if idx < len(stages):
            stages[idx]["status"] = "INFO_REQUESTED"
            stages[idx]["actor_name"] = actor_name
            stages[idx]["timestamp"] = now_iso
            stages[idx]["comments"] = comments_clean
        res = db.permission_requests.find_one_and_update(
            {"app_id": app_id, "status": current_status, "current_stage_index": idx, "locked": False},
            {"$set": {"status": "INFO_REQUESTED", "workflow_stages": stages, "updated_at": now_iso}},
            return_document=ReturnDocument.AFTER,
        )
        if not res:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Request state changed concurrently.")
        _record_approval_action(db, app_id=app_id, actor=actor, action="REQUEST_INFO", comments=comments_clean, stage=current_stage_name)
        append_audit_log(db, app_id=app_id, actor_id=actor["user_id"], action="INFO_REQUESTED", details=comments_clean)
        create_notification(
            db,
            user_id=req_doc["student_id"],
            app_id=app_id,
            title="Additional Information Required",
            message=f"{current_stage_name} requested more details on {app_id}: {comments_clean}",
            notif_type="warning",
        )
        res.pop("_id", None)
        return res

    if action in {"APPROVE", "FORWARD"}:
        elig = evaluate_eligibility(db, req_doc["student_id"])
        if not elig["eligible"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Approval blocked by 75% attendance gatekeeper: {elig['warning']}",
            )

        has_next_stage = (idx + 1) < len(stages)
        if action == "FORWARD" and not has_next_stage:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This is the final approval stage; use APPROVE to finalize and lock the request.",
            )

        if idx < len(stages):
            stages[idx]["status"] = "APPROVED"
            stages[idx]["actor_name"] = actor_name
            stages[idx]["timestamp"] = now_iso
            stages[idx]["comments"] = comments_clean

        if has_next_stage:
            next_idx = idx + 1
            next_stage_name = stages[next_idx]["stage_name"]
            next_role = stages[next_idx]["role"]
            res = db.permission_requests.find_one_and_update(
                {"app_id": app_id, "status": current_status, "current_stage_index": idx, "locked": False},
                {
                    "$set": {
                        "status": "UNDER_REVIEW",
                        "current_stage_index": next_idx,
                        "current_stage": next_stage_name,
                        "assigned_role": next_role,
                        "workflow_stages": stages,
                        "updated_at": now_iso,
                    }
                },
                return_document=ReturnDocument.AFTER,
            )
            if not res:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent approval conflict.")
            _record_approval_action(db, app_id=app_id, actor=actor, action=action, comments=comments_clean, stage=current_stage_name)
            append_audit_log(
                db,
                app_id=app_id,
                actor_id=actor["user_id"],
                action=f"STAGE_{action}",
                details=f"Completed {current_stage_name}; forwarded to {next_stage_name} ({next_role})",
            )
            create_notification(
                db,
                user_id=req_doc["student_id"],
                app_id=app_id,
                title="Application Forwarded",
                message=f"Application {app_id} cleared {current_stage_name} and moved to {next_stage_name}.",
                notif_type="info",
            )
            create_notification(
                db,
                target_role=next_role,
                app_id=app_id,
                title="Application Ready for Next Approval",
                message=f"Application {app_id} forwarded from {current_stage_name} awaits {next_stage_name}.",
                notif_type="info",
            )
            res.pop("_id", None)
            return res

        # Final approval -> APPROVED + locked + Digital Pass
        res = db.permission_requests.find_one_and_update(
            {"app_id": app_id, "status": current_status, "current_stage_index": idx, "locked": False},
            {
                "$set": {
                    "status": "APPROVED",
                    "locked": True,
                    "assigned_role": None,
                    "current_stage": "Final Approval Complete",
                    "workflow_stages": stages,
                    "updated_at": now_iso,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
        if not res:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Concurrent approval conflict.")
        _record_approval_action(db, app_id=app_id, actor=actor, action="APPROVE", comments=comments_clean, stage=current_stage_name)
        append_audit_log(
            db,
            app_id=app_id,
            actor_id=actor["user_id"],
            action="APPLICATION_APPROVED",
            details=f"Final approval completed by {actor_name} ({actor['role']}).",
        )
        _issue_digital_pass(db, res, one_time_use=bool(wf.get("one_time_pass", True)))
        res.pop("_id", None)
        return res

    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported workflow action.")
