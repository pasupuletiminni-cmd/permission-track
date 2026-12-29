from collections import defaultdict
from datetime import datetime, timedelta, timezone
import html as html_lib
import secrets
import time
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from pymongo import ReturnDocument
from pymongo.database import Database

from auth import (
    PORTAL_ALLOWED_ROLES,
    check_login_rate_limit,
    clear_auth_cookies,
    clear_login_failures,
    create_access_token,
    get_current_user,
    hash_password,
    record_login_failure,
    sanitize_user,
    set_auth_cookies,
    verify_password,
)
from config import get_settings
from database import get_db
from schemas.auth_schema import (
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
)
from services.attendance_adapter import SIMULATED_SOURCE_LABEL, evaluate_eligibility
from services.crypto_service import append_audit_log, compute_sha256_text
from services.email_service import build_verification_email, get_email_delivery_status
from services.notification_service import (
    get_user_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    send_email_with_status,
    send_transactional_email,
)

router = APIRouter(tags=["Authentication & Notifications"])

_resend_failures: dict[str, list[float]] = defaultdict(list)
RESEND_MAX_REQUESTS = 3
RESEND_WINDOW_SEC = 120


def reset_resend_rate_limiter() -> None:
    """Reset verification resend rate limiter state (used by automated tests)."""
    _resend_failures.clear()


def _check_resend_rate_limit(key: str) -> None:
    now = time.time()
    recent = [ts for ts in _resend_failures[key] if (now - ts) < RESEND_WINDOW_SEC]
    _resend_failures[key] = recent
    if len(recent) >= RESEND_MAX_REQUESTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many verification email requests. Please wait 2 minutes before requesting another email.",
        )


def _record_resend_attempt(key: str) -> None:
    _resend_failures[key].append(time.time())


def _portal_for_role(role: str) -> str:
    if role == "student":
        return "student"
    if role in {"faculty", "coordinator"}:
        return "faculty"
    if role in {"hod", "admin"}:
        return "hod_admin"
    if role in {"guard", "verifier"}:
        return "verifier"
    return "student"


def _issue_and_send_verification(
    db: Database,
    user_doc: dict,
    settings,
    *,
    keep_prior_on_fail: bool = False,
) -> dict:
    """
    Generate a cryptographically random verification token, dispatch a verification email via the
    configured provider (SMTP, Resend, or Brevo), and persist ONLY its SHA-256 hash in MongoDB.
    """
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    user_id = user_doc["user_id"]
    email_lower = user_doc["email"].lower().strip()
    display_name = user_doc.get("full_name") or user_doc.get("name") or "User"
    role = user_doc.get("role", "student")
    id_label = user_doc.get("registration_number") or user_doc.get("employee_id") or user_id
    expire_minutes = max(5, int(settings.EMAIL_VERIFICATION_EXPIRE_MINUTES))
    expires_at = now + timedelta(minutes=expire_minutes)

    raw_verify_token = secrets.token_urlsafe(32)
    token_hash = compute_sha256_text(raw_verify_token)
    base_frontend = settings.FRONTEND_URL.rstrip("/")
    verify_link = f"{base_frontend}/verify-email?token={raw_verify_token}"

    subject, text_body, html_body = build_verification_email(
        full_name=display_name,
        email=email_lower,
        role=role,
        identifier_label=id_label,
        verify_link=verify_link,
        expire_minutes=expire_minutes,
        app_name=settings.APP_NAME,
    )

    email_result = send_email_with_status(
        email_lower,
        subject,
        text_body,
        html_body=html_body,
    )

    if email_result["sent"] or not keep_prior_on_fail:
        db.email_verifications.update_many(
            {"user_id": user_id, "used": False},
            {"$set": {"used": True, "superseded": True, "superseded_at": now_iso}},
        )
        db.email_verifications.insert_one(
            {
                "token_id": f"EV-{uuid.uuid4().hex[:12].upper()}",
                "token_hash": token_hash,
                "user_id": user_id,
                "email": email_lower,
                "used": False,
                "superseded": False,
                "created_at": now_iso,
                "expires_at": expires_at,
            }
        )

    return {
        "expires_at": expires_at.isoformat(),
        "email_result": email_result,
    }


@router.get("/auth/email-status")
def email_delivery_status():
    """Return non-secret diagnostics for whether transactional email delivery is configured."""
    return get_email_delivery_status(get_settings())


def _validate_email_domain(email: str) -> None:
    allowed = get_settings().allowed_domain_list
    if not allowed:
        return
    domain = email.split("@")[-1].lower()
    if domain not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Email domain '{domain}' is not allowed. Use an official college domain ({', '.join(allowed)}).",
        )


@router.post("/auth/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Database = Depends(get_db)):
    identifier = payload.identifier.strip()
    client_host = request.client.host if request.client else "local"
    rate_key = f"{client_host}:{identifier.lower()}"
    check_login_rate_limit(rate_key)

    user = db.users.find_one(
        {
            "$or": [
                {"email": identifier.lower()},
                {"email": identifier},
                {"registration_number": identifier.upper()},
                {"roll_number": identifier.upper()},
                {"employee_id": identifier.upper()},
            ]
        }
    )

    if not user:
        record_login_failure(rate_key)
        append_audit_log(
            db,
            app_id="SYSTEM",
            actor_id="ANONYMOUS",
            action="LOGIN_FAILED_UNKNOWN_ACCOUNT",
            details=f"Portal={payload.portal}",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No account found. Please create an account using Sign Up.",
        )

    if not verify_password(payload.password, user.get("password_hash", "")):
        record_login_failure(rate_key)
        append_audit_log(
            db,
            app_id="SYSTEM",
            actor_id=user["user_id"],
            action="LOGIN_FAILED_BAD_PASSWORD",
            details=f"Portal={payload.portal}",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password. Please try again.",
        )

    if user.get("account_status", "active") != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is inactive or suspended. Please contact your campus administrator.",
        )

    settings = get_settings()
    if settings.EMAIL_VERIFICATION_REQUIRED and not user.get("email_verified", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your email address is not verified yet. Please verify your email before logging in.",
        )

    allowed_roles = PORTAL_ALLOWED_ROLES.get(payload.portal, set())
    if user.get("role") not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role mismatch: account role '{user.get('role')}' cannot sign in through the '{payload.portal}' portal.",
        )

    clear_login_failures(rate_key)
    now_iso = datetime.now(timezone.utc).isoformat()
    db.users.update_one(
        {"user_id": user["user_id"]},
        {"$set": {"last_login": now_iso, "updated_at": now_iso}},
    )
    user["last_login"] = now_iso

    token, _, expires_at = create_access_token(user)
    csrf_token = set_auth_cookies(response, token)

    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=user["user_id"],
        action="USER_LOGIN",
        details=f"Portal={payload.portal} Role={user['role']}",
    )

    user_data = sanitize_user(user)
    if user_data["role"] == "student":
        user_data["eligibility"] = evaluate_eligibility(db, user_data["user_id"])

    return {
        "access_token": token,
        "token_type": "bearer",
        "csrf_token": csrf_token,
        "expires_at": expires_at.isoformat(),
        "user": user_data,
    }


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register_account(payload: RegisterRequest, response: Response, db: Database = Depends(get_db)):
    settings = get_settings()
    email_lower = payload.email.lower().strip()
    _validate_email_domain(email_lower)

    if db.users.find_one({"email": email_lower}):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    assigned_role = "student"
    emp_id = None
    reg_num = payload.registration_number

    if payload.invitation_code:
        code_hash = compute_sha256_text(payload.invitation_code.strip().upper())
        inv = db.staff_invitations.find_one({"code_hash": code_hash, "used": False})
        if not inv:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or already consumed staff invitation code. Ask an Administrator to issue a PT-INV code.",
            )
        inv_exp = inv["expires_at"]
        if inv_exp.tzinfo is None:
            inv_exp = inv_exp.replace(tzinfo=timezone.utc)
        if inv_exp < now:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Staff invitation code has expired. Request a new code from an administrator.",
            )
        if inv.get("bound_email") and inv["bound_email"].lower() != email_lower:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This invitation code is restricted to a different official college email.",
            )
        if not payload.employee_id or len(payload.employee_id.strip()) < 2:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Employee ID is required for staff registration.",
            )
        emp_id = payload.employee_id.strip().upper()
        if db.users.find_one({"employee_id": emp_id}):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Employee ID already exists.")

        # Atomically claim the single-use invitation code so concurrent registrations cannot reuse it
        claimed_inv = db.staff_invitations.find_one_and_update(
            {"invitation_id": inv["invitation_id"], "used": False},
            {"$set": {"used": True, "used_by": email_lower, "used_at": now_iso}},
            return_document=ReturnDocument.BEFORE,
        )
        if not claimed_inv:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or already consumed staff invitation code.",
            )
        # Authoritative role comes strictly from the admin-created invitation record
        assigned_role = claimed_inv["role"]
        reg_num = None
    else:
        # Public registration WITHOUT valid invitation code cannot claim any privileged role
        if payload.role and payload.role.lower() != "student":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Public registration is restricted to students. Privileged roles require an admin invitation code.",
            )
        if not reg_num:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Student registration number / roll number is required.",
            )
        if db.users.find_one({"$or": [{"registration_number": reg_num}, {"roll_number": reg_num}]}):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this student registration number already exists.",
            )

    prefix = "STU" if assigned_role == "student" else assigned_role[:3].upper()
    user_id = f"{prefix}-{uuid.uuid4().hex[:8].upper()}"
    email_verified = not settings.EMAIL_VERIFICATION_REQUIRED

    user_doc = {
        "user_id": user_id,
        "full_name": payload.full_name,
        "name": payload.full_name,
        "email": email_lower,
        "registration_number": reg_num,
        "roll_number": reg_num,
        "employee_id": emp_id,
        "department": payload.department.strip(),
        "year": (payload.year or "3rd Year").strip() if assigned_role == "student" else None,
        "semester": (payload.semester or "6th Sem").strip() if assigned_role == "student" else None,
        "phone_number": payload.phone_number,
        "designation": (payload.designation or "").strip() or None,
        "role": assigned_role,
        "password_hash": hash_password(payload.password),
        "email_verified": email_verified,
        "account_status": "active",
        "created_at": now_iso,
        "updated_at": now_iso,
        "last_login": None,
    }
    db.users.insert_one(user_doc)

    if assigned_role == "student":
        db.attendance_records.insert_one(
            {
                "student_id": user_id,
                "attendance_pct": 0.0,
                "present_days": 0,
                "total_days": 0,
                "monthly_quota_used": 0,
                "subjects": [],
                "last_synced_at": now_iso,
                "source": SIMULATED_SOURCE_LABEL,
            }
        )

    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=user_id,
        action="USER_REGISTERED",
        details=f"Role={assigned_role} Reg={reg_num or emp_id} Dept={payload.department}",
    )

    if settings.EMAIL_VERIFICATION_REQUIRED:
        issued = _issue_and_send_verification(db, user_doc, settings)
        email_res = issued["email_result"]
        if email_res["sent"]:
            msg = (
                f"Verification email sent to {email_lower}. "
                "Open your inbox and click Approve & Verify My Email to activate your account."
            )
        else:
            msg = (
                "Account saved as unverified, but unable to send verification email: "
                f"{email_res['detail']}"
            )
        return {
            "message": msg,
            "user": sanitize_user(user_doc),
            "email_verified": False,
            "verification_required": True,
            "email_sent": email_res["sent"],
            "email_status": email_res["status"],
            "email_provider": email_res.get("provider"),
            "email_error": None if email_res["sent"] else email_res["detail"],
            "smtp_configured": email_res["status"] != "not_configured",
        }

    token, _, expires_at = create_access_token(user_doc)
    csrf_token = set_auth_cookies(response, token)
    clean = sanitize_user(user_doc)
    if clean["role"] == "student":
        clean["eligibility"] = evaluate_eligibility(db, user_id)
    return {
        "message": "Registration successful.",
        "access_token": token,
        "token_type": "bearer",
        "csrf_token": csrf_token,
        "expires_at": expires_at.isoformat(),
        "email_verified": True,
        "verification_required": False,
        "user": clean,
    }


@router.post("/auth/verify-email")
def verify_email(payload: VerifyEmailRequest, db: Database = Depends(get_db)):
    raw_token = payload.token.strip()
    if len(raw_token) < 6:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": "Invalid verification link.", "error_code": "INVALID_TOKEN"},
        )

    token_hash = compute_sha256_text(raw_token)
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    atomic_filter: dict = {
        "token_hash": token_hash,
        "used": False,
        "superseded": {"$ne": True},
        "expires_at": {"$gt": now},
    }
    if payload.email:
        atomic_filter["email"] = payload.email.lower().strip()

    # Atomically claim the single-use token so concurrent verification requests cannot double-consume it
    consumed = db.email_verifications.find_one_and_update(
        atomic_filter,
        {"$set": {"used": True, "consumed_at": now_iso}},
        return_document=ReturnDocument.BEFORE,
    )

    if consumed:
        exp = consumed.get("expires_at")
        if exp is not None:
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp <= now:
                return JSONResponse(
                    status_code=status.HTTP_410_GONE,
                    content={
                        "detail": "Verification link expired. Please request a new verification email.",
                        "error_code": "TOKEN_EXPIRED",
                    },
                )

        user = db.users.find_one({"user_id": consumed["user_id"]})
        if not user or user.get("account_status", "active") != "active":
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"detail": "Invalid verification link.", "error_code": "INVALID_TOKEN"},
            )

        stored_email = (consumed.get("email") or "").lower().strip()
        if stored_email and stored_email != user["email"].lower().strip():
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"detail": "Invalid verification link.", "error_code": "INVALID_TOKEN"},
            )

        db.users.update_one(
            {"user_id": user["user_id"]},
            {"$set": {"email_verified": True, "email_verified_at": now_iso, "updated_at": now_iso}},
        )
        # Invalidate any other remaining tokens for this user
        db.email_verifications.update_many(
            {"user_id": user["user_id"], "used": False},
            {"$set": {"used": True, "superseded": True, "superseded_at": now_iso}},
        )
        append_audit_log(
            db,
            app_id="SYSTEM",
            actor_id=user["user_id"],
            action="EMAIL_VERIFIED",
            details="Email address verified successfully.",
        )
        return {
            "message": "Email verification successful. You may now log in.",
            "email_verified": True,
            "status": "verified",
            "portal": _portal_for_role(user.get("role", "student")),
        }

    # Diagnose exact rejection reason without consuming or modifying user verification state
    existing = db.email_verifications.find_one({"token_hash": token_hash})
    if not existing:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": "Invalid verification link.", "error_code": "INVALID_TOKEN"},
        )

    if payload.email and existing.get("email") and existing["email"].lower().strip() != payload.email.lower().strip():
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": "Invalid verification link.", "error_code": "INVALID_TOKEN"},
        )

    if existing.get("used") or existing.get("superseded"):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": "Verification link already used.", "error_code": "TOKEN_ALREADY_USED"},
        )

    exp = existing.get("expires_at")
    if exp is not None:
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp <= now:
            return JSONResponse(
                status_code=status.HTTP_410_GONE,
                content={
                    "detail": "Verification link expired. Please request a new verification email.",
                    "error_code": "TOKEN_EXPIRED",
                },
            )

    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": "Invalid verification link.", "error_code": "INVALID_TOKEN"},
    )


@router.post("/auth/resend-verification")
def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    db: Database = Depends(get_db),
):
    settings = get_settings()
    email_lower = payload.email.lower().strip()
    client_host = request.client.host if request.client else "local"
    rate_key = f"{client_host}:{email_lower}"
    _check_resend_rate_limit(rate_key)
    _record_resend_attempt(rate_key)

    user = db.users.find_one({"email": email_lower})
    if not user:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={
                "detail": "No account found for that email address. Please sign up first.",
                "error_code": "USER_NOT_FOUND",
                "email_sent": False,
            },
        )

    if user.get("account_status", "active") != "active":
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "detail": "Your account is inactive or suspended. Please contact your campus administrator.",
                "error_code": "ACCOUNT_INACTIVE",
                "email_sent": False,
            },
        )

    if user.get("email_verified", False):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "detail": "Your email address is already verified. You may log in directly.",
                "error_code": "ALREADY_VERIFIED",
                "email_sent": False,
            },
        )

    issued = _issue_and_send_verification(db, user, settings, keep_prior_on_fail=True)
    email_res = issued["email_result"]

    if not email_res["sent"]:
        append_audit_log(
            db,
            app_id="SYSTEM",
            actor_id=user["user_id"],
            action="EMAIL_VERIFICATION_SEND_FAILED",
            details=f"Status={email_res['status']}",
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "detail": f"Unable to send verification email: {email_res['detail']}",
                "error_code": (
                    "SMTP_NOT_CONFIGURED" if email_res["status"] == "not_configured" else "EMAIL_DELIVERY_FAILED"
                ),
                "email_sent": False,
                "email_status": email_res["status"],
                "smtp_configured": email_res["status"] != "not_configured",
            },
        )

    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=user["user_id"],
        action="EMAIL_VERIFICATION_RESENT",
        details="Fresh email verification token issued and sent.",
    )
    return {
        "message": "Verification email sent successfully.",
        "email_sent": True,
        "email_status": "sent",
        "expires_at": issued["expires_at"],
    }


@router.get("/auth/account-status")
def get_account_status(
    identifier: str | None = Query(default=None),
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    target_user = current_user
    if identifier and current_user["role"] == "admin":
        found = db.users.find_one(
            {
                "$or": [
                    {"email": identifier.lower().strip()},
                    {"user_id": identifier.strip()},
                    {"registration_number": identifier.strip().upper()},
                    {"employee_id": identifier.strip().upper()},
                ]
            },
            {"_id": 0, "password_hash": 0},
        )
        if not found:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
        target_user = found

    return {
        "user_id": target_user["user_id"],
        "role": target_user["role"],
        "account_status": target_user.get("account_status", "active"),
        "email_verified": target_user.get("email_verified", False),
        "last_login": target_user.get("last_login"),
    }


@router.get("/auth/me")
def get_me(current_user: dict = Depends(get_current_user), db: Database = Depends(get_db)):
    data = {k: v for k, v in current_user.items() if not k.startswith("_token_")}
    if data.get("role") == "student":
        data["eligibility"] = evaluate_eligibility(db, data["user_id"])
    return data


@router.post("/auth/logout")
def logout(
    response: Response,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    jti = current_user.get("_token_jti")
    exp_ts = current_user.get("_token_exp")
    if jti:
        expires_at = (
            datetime.fromtimestamp(exp_ts, tz=timezone.utc)
            if exp_ts
            else datetime.now(timezone.utc) + timedelta(hours=8)
        )
        db.revoked_tokens.update_one(
            {"jti": jti},
            {"$set": {"jti": jti, "user_id": current_user["user_id"], "expires_at": expires_at}},
            upsert=True,
        )
    clear_auth_cookies(response)
    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=current_user["user_id"],
        action="USER_LOGOUT",
        details="Session revoked and cookies cleared.",
    )
    return {"message": "Logged out successfully."}


@router.post("/auth/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Database = Depends(get_db)):
    settings = get_settings()
    identifier = payload.identifier.strip()
    user = db.users.find_one(
        {
            "$or": [
                {"email": identifier.lower()},
                {"registration_number": identifier.upper()},
                {"roll_number": identifier.upper()},
                {"employee_id": identifier.upper()},
            ]
        }
    )
    # Never reveal whether a particular email/account exists
    response: dict = {
        "message": "If an active account matches that email or identifier, password reset instructions have been issued."
    }
    if user and user.get("account_status", "active") == "active":
        # Invalidate old reset tokens for this user
        db.password_resets.update_many(
            {"user_id": user["user_id"], "used": False},
            {"$set": {"used": True}},
        )
        raw_token = secrets.token_urlsafe(24)
        token_hash = compute_sha256_text(raw_token)
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)
        db.password_resets.insert_one(
            {
                "token_hash": token_hash,
                "user_id": user["user_id"],
                "used": False,
                "expires_at": expires_at,
            }
        )
        reset_link = f"{settings.FRONTEND_URL}/login/student?reset_token={raw_token}"
        smtp_sent = send_transactional_email(
            user["email"],
            "Permission Track Password Reset",
            f"Use this single-use token (expires in 15 minutes) to reset your password:\n{reset_link}\nToken: {raw_token}\n",
        )
        if not smtp_sent and settings.ENVIRONMENT == "development":
            response["dev_reset_token"] = raw_token
    return response


@router.post("/auth/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Database = Depends(get_db)):
    token_hash = compute_sha256_text(payload.token.strip())
    rec = db.password_resets.find_one({"token_hash": token_hash, "used": False})
    now = datetime.now(timezone.utc)
    if not rec:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset token.")
    exp = rec["expires_at"]
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired.")

    now_ts = now.timestamp()
    db.users.update_one(
        {"user_id": rec["user_id"]},
        {
            "$set": {
                "password_hash": hash_password(payload.new_password),
                "tokens_valid_after": now_ts,
                "updated_at": now.isoformat(),
            }
        },
    )
    db.password_resets.update_many(
        {"user_id": rec["user_id"], "used": False},
        {"$set": {"used": True}},
    )
    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=rec["user_id"],
        action="PASSWORD_RESET",
        details="Password updated and prior active JWT sessions invalidated.",
    )
    return {"message": "Password reset successful. Please sign in with your new password."}


@router.get("/notifications")
def list_notifications(current_user: dict = Depends(get_current_user), db: Database = Depends(get_db)):
    return get_user_notifications(db, current_user)


@router.post("/notifications/{notification_id}/read")
def read_notification(
    notification_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    ok = mark_notification_read(db, notification_id, current_user)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    return {"message": "Marked as read."}


@router.post("/notifications/read-all")
def read_all_notifications(current_user: dict = Depends(get_current_user), db: Database = Depends(get_db)):
    count = mark_all_notifications_read(db, current_user)
    return {"message": "All notifications marked as read.", "updated": count}
