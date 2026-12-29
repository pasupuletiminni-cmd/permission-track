from collections import defaultdict
from datetime import datetime, timedelta, timezone
import time
from typing import Literal, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, model_validator
from pymongo.database import Database

from auth import get_current_user, require_roles
from database import get_db
from services.crypto_service import (
    append_audit_log,
    compute_sha256_text,
    generate_qr_data_url,
    generate_qr_png_bytes,
    generate_signed_qr_token,
    generate_totp_sha256,
    reveal_totp_secret,
    verify_signed_qr_token,
    verify_totp_sha256,
)
from services.notification_service import create_notification
from services.workflow_engine import APPROVED_PASS_STATUSES

router = APIRouter(tags=["Digital Pass, QR & TOTP Verification"])

_failed_attempts: dict[str, list[float]] = defaultdict(list)
RATE_LIMIT_MAX_FAILS = 5
RATE_LIMIT_WINDOW_SEC = 60


class VerifyPassUnifiedPayload(BaseModel):
    code: Optional[str] = None
    app_id: Optional[str] = None
    qr_token: Optional[str] = None
    expected_venue: Optional[str] = None
    action: Literal["VERIFY", "CHECK_IN", "CHECK_OUT"] = "CHECK_IN"

    @model_validator(mode="after")
    def validate_mode(self):
        if not self.qr_token and not self.code:
            raise ValueError("Provide either a scanned qr_token or a 6-digit TOTP code.")
        if self.code is not None and (not self.code.isdigit() or len(self.code) != 6):
            raise ValueError("Manual verification code must be a 6-digit number.")
        return self


def reset_rate_limiter() -> None:
    _failed_attempts.clear()


def _check_rate_limit(key: str) -> None:
    now = time.time()
    recent = [ts for ts in _failed_attempts[key] if (now - ts) < RATE_LIMIT_WINDOW_SEC]
    _failed_attempts[key] = recent
    if len(recent) >= RATE_LIMIT_MAX_FAILS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many invalid pass verification attempts. Please wait 60 seconds before trying again.",
        )


def _record_failure(key: str) -> None:
    _failed_attempts[key].append(time.time())


def _build_pass_payload(db: Database, app_id: str, current_user: dict) -> dict:
    req_doc = db.permission_requests.find_one({"app_id": app_id}, {"_id": 0})
    if not req_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Permission application not found.")

    if current_user["role"] == "student" and req_doc["student_id"] != current_user["user_id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only view your own digital pass.")
    if current_user["role"] not in {"student", "admin", "hod"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to retrieve live student pass credentials.")

    if req_doc["status"] not in APPROVED_PASS_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Digital pass is only available after final approval.",
        )

    pass_doc = db.digital_passes.find_one({"app_id": app_id})
    if not pass_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Digital pass record missing.")

    student = db.users.find_one({"user_id": req_doc["student_id"]}, {"_id": 0, "password_hash": 0}) or {}
    raw_secret = reveal_totp_secret(pass_doc["secret_reference"])
    code, remaining_seconds, time_step = generate_totp_sha256(raw_secret)
    qr_token, qr_exp = generate_signed_qr_token(pass_id=pass_doc["pass_id"], app_id=app_id)
    qr_image_data_url = generate_qr_data_url(qr_token)

    return {
        "pass_id": pass_doc["pass_id"],
        "qr_reference": pass_doc.get("qr_reference") or pass_doc["pass_id"],
        "app_id": app_id,
        "student_name": student.get("full_name") or student.get("name"),
        "registration_number": student.get("registration_number") or student.get("roll_number"),
        "roll_number": student.get("registration_number") or student.get("roll_number"),
        "department": student.get("department"),
        "category": req_doc["category"],
        "venue": req_doc["venue"],
        "date": req_doc["date"],
        "time_slot": req_doc["time_slot"],
        "request_status": req_doc["status"],
        "code": code,
        "remaining_seconds": remaining_seconds,
        "period": 30,
        "algorithm": "HMAC-SHA256",
        "time_step": time_step,
        "qr_token": qr_token,
        "qr_image_data_url": qr_image_data_url,
        "qr_expires_at": qr_exp,
        "one_time_use": pass_doc.get("one_time_use", True),
        "used": pass_doc.get("used", False),
        "checked_in_at": pass_doc.get("checked_in_at"),
        "checked_out_at": pass_doc.get("checked_out_at"),
        "status": pass_doc.get("status", "ACTIVE"),
        "expiry": pass_doc["expiry"],
        "security_note": "Short-lived signed QR token and 30s rotating TOTP code reduce stale screenshot reuse; live verifier check required.",
    }


@router.get("/pass/{app_id}")
def get_digital_pass(
    app_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    return _build_pass_payload(db, app_id, current_user)


@router.get("/pass/{app_id}/qr-image")
def get_digital_pass_qr_png(
    app_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    data = _build_pass_payload(db, app_id, current_user)
    png_bytes = generate_qr_png_bytes(data["qr_token"])
    return Response(content=png_bytes, media_type="image/png")


@router.get("/pass/{app_id}/totp")
def get_digital_pass_totp(
    app_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    return _build_pass_payload(db, app_id, current_user)


@router.post("/pass/{app_id}/revoke")
def revoke_digital_pass(
    app_id: str,
    current_user: dict = Depends(require_roles(["hod", "admin"])),
    db: Database = Depends(get_db),
):
    pass_doc = db.digital_passes.find_one({"app_id": app_id})
    if not pass_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Digital pass not found.")
    now_iso = datetime.now(timezone.utc).isoformat()
    db.digital_passes.update_one(
        {"app_id": app_id},
        {"$set": {"status": "REVOKED", "revoked_at": now_iso, "revoked_by": current_user["user_id"]}},
    )
    append_audit_log(
        db,
        app_id=app_id,
        actor_id=current_user["user_id"],
        action="PASS_REVOKED",
        details=f"Pass {pass_doc['pass_id']} revoked by {current_user.get('full_name') or current_user.get('name')}.",
    )
    create_notification(
        db,
        user_id=pass_doc["student_id"],
        app_id=app_id,
        title="Digital Pass Revoked",
        message=f"Your digital permission pass for {app_id} has been revoked by {current_user['role']}.",
        notif_type="error",
    )
    return {"app_id": app_id, "pass_id": pass_doc["pass_id"], "status": "REVOKED"}


@router.post("/verify-pass")
def verify_digital_pass(
    payload: VerifyPassUnifiedPayload,
    request: Request,
    current_user: dict = Depends(require_roles(["guard", "verifier", "faculty", "coordinator", "hod", "admin"])),
    db: Database = Depends(get_db),
):
    rate_key = f"{current_user['user_id']}:{request.client.host if request.client else 'local'}"
    _check_rate_limit(rate_key)

    now = datetime.now(timezone.utc)
    verifier_name = current_user.get("full_name") or current_user.get("name") or current_user["user_id"]
    cred_hash = compute_sha256_text(payload.qr_token or payload.code or "")

    def log_attempt(
        app_id_val: str,
        pass_id_val: str | None,
        ok: bool,
        ver_status: str,
        reason_msg: str,
        step: int | None = None,
        mode: str = "TOTP",
    ):
        rec = {
            "verification_id": f"VER-{uuid.uuid4().hex[:12].upper()}",
            "pass_id": pass_id_val,
            "app_id": app_id_val,
            "verifier_id": current_user["user_id"],
            "verifier_name": verifier_name,
            "mode": mode,
            "action": payload.action,
            "verification_status": ver_status,
            "submitted_code_hash": cred_hash,
            "success": ok,
            "reason": reason_msg,
            "time_step_used": step,
            "timestamp": now.isoformat(),
        }
        db.verification_records.insert_one(rec)
        rec.pop("_id", None)
        return rec

    pass_doc = None
    matched_step = None
    mode_used = "QR" if payload.qr_token else "TOTP"

    # --- PATH A: SIGNED QR TOKEN VERIFICATION ---
    if payload.qr_token:
        qr_state, qr_data = verify_signed_qr_token(payload.qr_token)
        if qr_state == "INVALID" or not qr_data:
            _record_failure(rate_key)
            log_attempt("UNKNOWN", None, False, "INVALID", "Invalid or forged QR signature.", mode="QR")
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="INVALID: QR verification signature is invalid.")
        if qr_state == "EXPIRED":
            _record_failure(rate_key)
            log_attempt(qr_data.get("aid", "UNKNOWN"), qr_data.get("pid"), False, "EXPIRED", "QR token expired.", mode="QR")
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="EXPIRED: QR verification token has expired. Refresh student pass.")

        app_id_clean = qr_data["aid"]
        pass_doc = db.digital_passes.find_one({"pass_id": qr_data["pid"], "app_id": app_id_clean})
        if not pass_doc:
            _record_failure(rate_key)
            log_attempt(app_id_clean, qr_data["pid"], False, "INVALID", "Pass record does not exist.", mode="QR")
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="INVALID: Pass record not found.")

    # --- PATH B: MANUAL 6-DIGIT TOTP VERIFICATION ---
    else:
        assert payload.code is not None
        if payload.app_id:
            app_id_clean = payload.app_id.strip().upper()
            req_doc = db.permission_requests.find_one({"app_id": app_id_clean}, {"_id": 0})
            if not req_doc:
                _record_failure(rate_key)
                log_attempt(app_id_clean, None, False, "INVALID", "Application ID not found.")
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="INVALID: Application not found.")
            if req_doc["status"] not in APPROVED_PASS_STATUSES:
                _record_failure(rate_key)
                log_attempt(app_id_clean, None, False, "NOT APPROVED", f"Application status is {req_doc['status']}.")
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"NOT APPROVED: Application status is {req_doc['status']}.")
            pass_doc = db.digital_passes.find_one({"app_id": app_id_clean})
            if not pass_doc:
                _record_failure(rate_key)
                log_attempt(app_id_clean, None, False, "INVALID", "Digital pass not issued.")
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="INVALID: Digital pass not found.")
        else:
            candidates = list(db.digital_passes.find({}))
            for cand in candidates:
                try:
                    sec = reveal_totp_secret(cand["secret_reference"])
                    ok, step = verify_totp_sha256(sec, payload.code, valid_window=1)
                    if ok:
                        pass_doc = cand
                        matched_step = step
                        break
                except Exception:
                    continue
            if not pass_doc:
                _record_failure(rate_key)
                log_attempt("UNKNOWN", None, False, "INVALID", "No matching pass for submitted 6-digit TOTP.")
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="INVALID: Incorrect or expired 6-digit code.")

    app_id_val = pass_doc["app_id"]
    req_doc = db.permission_requests.find_one({"app_id": app_id_val}, {"_id": 0})
    student = db.users.find_one({"user_id": pass_doc["student_id"]}, {"_id": 0, "password_hash": 0}) or {}

    if not req_doc or req_doc["status"] not in APPROVED_PASS_STATUSES:
        _record_failure(rate_key)
        log_attempt(app_id_val, pass_doc["pass_id"], False, "NOT APPROVED", "Application is not approved.", mode=mode_used)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="NOT APPROVED: Application is not approved.")

    if pass_doc.get("status") == "REVOKED":
        _record_failure(rate_key)
        log_attempt(app_id_val, pass_doc["pass_id"], False, "REVOKED", "Digital pass has been revoked.", mode=mode_used)
        append_audit_log(db, app_id=app_id_val, actor_id=current_user["user_id"], action="REVOKED_PASS_REJECTED", details="Attempted use of revoked pass.")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="REVOKED: This digital permission pass has been revoked.")

    # Check pass expiry timestamp
    try:
        expiry_dt = datetime.fromisoformat(pass_doc["expiry"])
        if expiry_dt.tzinfo is None:
            expiry_dt = expiry_dt.replace(tzinfo=timezone.utc)
        if now > expiry_dt:
            db.digital_passes.update_one({"pass_id": pass_doc["pass_id"]}, {"$set": {"status": "EXPIRED"}})
            _record_failure(rate_key)
            log_attempt(app_id_val, pass_doc["pass_id"], False, "EXPIRED", "Digital pass expired.", mode=mode_used)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="EXPIRED: Digital pass validity window has expired.")
    except ValueError:
        pass

    # Check scheduled permission date & end time (reject passes from past dates)
    try:
        local_today = (now + timedelta(hours=5, minutes=30)).date()
        req_date = datetime.strptime(req_doc["date"], "%Y-%m-%d").date()
        if req_date < local_today:
            _record_failure(rate_key)
            log_attempt(app_id_val, pass_doc["pass_id"], False, "EXPIRED", f"Scheduled date {req_doc['date']} has passed.", mode=mode_used)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"EXPIRED: Scheduled permission date ({req_doc['date']}) has already passed.")
    except ValueError:
        pass

    # Check checkpoint venue match when specified
    if payload.expected_venue and payload.expected_venue.strip():
        if payload.expected_venue.strip().lower() != req_doc["venue"].strip().lower():
            _record_failure(rate_key)
            msg = f"INVALID: Venue mismatch. Pass is approved for '{req_doc['venue']}', not '{payload.expected_venue.strip()}'."
            log_attempt(app_id_val, pass_doc["pass_id"], False, "INVALID", msg, mode=mode_used)
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg)

    # Verify TOTP if manual code mode
    if not payload.qr_token and matched_step is None:
        raw_secret = reveal_totp_secret(pass_doc["secret_reference"])
        valid_totp, matched_step = verify_totp_sha256(raw_secret, payload.code or "", valid_window=1)
        if not valid_totp:
            _record_failure(rate_key)
            log_attempt(app_id_val, pass_doc["pass_id"], False, "INVALID", "Invalid or expired 6-digit TOTP code.", mode="TOTP")
            append_audit_log(db, app_id=app_id_val, actor_id=current_user["user_id"], action="PASS_VERIFICATION_FAILED", details="Invalid or expired TOTP code.")
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="INVALID: Incorrect or expired 6-digit verification code.")

    # Handle CHECK_OUT vs CHECK_IN / VERIFY replay rules
    if payload.action == "CHECK_OUT":
        if not pass_doc.get("checked_in_at"):
            _record_failure(rate_key)
            log_attempt(app_id_val, pass_doc["pass_id"], False, "INVALID", "Cannot check out before entry check-in.", matched_step, mode=mode_used)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Student has not checked in yet.")
        if pass_doc.get("checked_out_at"):
            _record_failure(rate_key)
            log_attempt(app_id_val, pass_doc["pass_id"], False, "ALREADY USED", "Student already checked out.", matched_step, mode=mode_used)
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="ALREADY USED: Exit has already been recorded.")
        db.digital_passes.update_one(
            {"pass_id": pass_doc["pass_id"]},
            {"$set": {"checked_out_at": now.isoformat(), "status": "USED", "used": True, "used_at": now.isoformat()}},
        )
        db.permission_requests.update_one(
            {"app_id": app_id_val},
            {"$set": {"status": "CHECKED_OUT", "updated_at": now.isoformat()}},
        )
        ver_rec = log_attempt(app_id_val, pass_doc["pass_id"], True, "VALID", "Exit (CHECKED_OUT) recorded.", matched_step, mode=mode_used)
        append_audit_log(db, app_id=app_id_val, actor_id=current_user["user_id"], action="PASS_CHECKED_OUT", details=f"Exit recorded via {mode_used}.")
        return {
            "verified": True,
            "verification_status": "VALID",
            "message": "Exit (CHECKED_OUT) Recorded Successfully.",
            "verification": ver_rec,
            "pass_details": {
                "pass_id": pass_doc["pass_id"],
                "app_id": app_id_val,
                "student_name": student.get("full_name") or student.get("name"),
                "registration_number": student.get("registration_number") or student.get("roll_number"),
                "roll_number": student.get("registration_number") or student.get("roll_number"),
                "department": student.get("department"),
                "category": req_doc["category"],
                "venue": req_doc["venue"],
                "date": req_doc["date"],
                "time_slot": req_doc["time_slot"],
                "status": "CHECKED_OUT",
            },
        }

    # Replay protection for VERIFY / CHECK_IN
    if pass_doc.get("one_time_use", True) and pass_doc.get("used"):
        _record_failure(rate_key)
        log_attempt(app_id_val, pass_doc["pass_id"], False, "ALREADY USED", "One-time pass already used.", matched_step, mode=mode_used)
        append_audit_log(db, app_id=app_id_val, actor_id=current_user["user_id"], action="PASS_REPLAY_BLOCKED", details="Attempted reuse of one-time pass.")
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="ALREADY USED: This one-time digital pass has already been used.")

    if matched_step is not None and pass_doc.get("last_used_step") == matched_step:
        _record_failure(rate_key)
        log_attempt(app_id_val, pass_doc["pass_id"], False, "ALREADY USED", "Duplicate TOTP attempt in same 30s window.", matched_step, mode="TOTP")
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="ALREADY USED: This 6-digit code window was already verified.")

    update_fields: dict = {"checked_in_at": pass_doc.get("checked_in_at") or now.isoformat()}
    if matched_step is not None:
        update_fields["last_used_step"] = matched_step
    if pass_doc.get("one_time_use", True):
        update_fields["used"] = True
        update_fields["used_at"] = now.isoformat()
        update_fields["status"] = "USED"

    db.digital_passes.update_one({"pass_id": pass_doc["pass_id"]}, {"$set": update_fields})
    if payload.action == "CHECK_IN":
        db.permission_requests.update_one(
            {"app_id": app_id_val},
            {"$set": {"status": "CHECKED_IN", "updated_at": now.isoformat()}},
        )

    ver_rec = log_attempt(app_id_val, pass_doc["pass_id"], True, "VALID", f"Pass verified ({payload.action}) via {mode_used}.", matched_step, mode=mode_used)
    append_audit_log(
        db,
        app_id=app_id_val,
        actor_id=current_user["user_id"],
        action=f"PASS_VERIFIED_{payload.action}",
        details=f"Verified via {mode_used} for {pass_doc['pass_id']}.",
    )

    return {
        "verified": True,
        "verification_status": "VALID",
        "message": "VALID: Digital Permission Pass Verified Successfully.",
        "verification": ver_rec,
        "pass_details": {
            "pass_id": pass_doc["pass_id"],
            "app_id": app_id_val,
            "student_name": student.get("full_name") or student.get("name"),
            "registration_number": student.get("registration_number") or student.get("roll_number"),
            "roll_number": student.get("registration_number") or student.get("roll_number"),
            "department": student.get("department"),
            "category": req_doc["category"],
            "venue": req_doc["venue"],
            "date": req_doc["date"],
            "time_slot": req_doc["time_slot"],
            "one_time_use": pass_doc.get("one_time_use", True),
            "status": update_fields.get("status", pass_doc["status"]),
            "request_status": "CHECKED_IN" if payload.action == "CHECK_IN" else req_doc["status"],
        },
    }


@router.get("/verify-pass/history")
def list_verification_history(
    current_user: dict = Depends(require_roles(["guard", "verifier", "faculty", "coordinator", "hod", "admin"])),
    db: Database = Depends(get_db),
):
    records = list(db.verification_records.find({}, {"_id": 0}).sort("timestamp", -1).limit(50))
    return {"verifications": records}
