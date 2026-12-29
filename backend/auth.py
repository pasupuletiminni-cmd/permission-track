from collections import defaultdict
from datetime import datetime, timedelta, timezone
import secrets
import time
from typing import Callable, Iterable
import uuid
import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database

from config import get_settings
from database import get_db

bearer_scheme = HTTPBearer(auto_error=False)

AUTH_COOKIE_NAME = "pt_access_token"
CSRF_COOKIE_NAME = "pt_csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"

PORTAL_ALLOWED_ROLES: dict[str, set[str]] = {
    "student": {"student"},
    "faculty": {"faculty", "coordinator"},
    "hod_admin": {"hod", "admin"},
    "verifier": {"guard", "verifier"},
}

STAFF_ROLES = {"faculty", "coordinator", "hod", "admin", "guard", "verifier"}
APPROVER_ROLES = {"faculty", "coordinator", "hod", "admin"}

# Sliding-window login rate limiter: {client_key: [failure_timestamps]}
_login_failures: dict[str, list[float]] = defaultdict(list)
LOGIN_MAX_FAILS = 5
LOGIN_WINDOW_SEC = 60


def reset_login_rate_limiter() -> None:
    """Reset login rate limiter state (for automated tests)."""
    _login_failures.clear()


def check_login_rate_limit(key: str) -> None:
    now = time.time()
    recent = [ts for ts in _login_failures[key] if (now - ts) < LOGIN_WINDOW_SEC]
    _login_failures[key] = recent
    if len(recent) >= LOGIN_MAX_FAILS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please wait 60 seconds before trying again.",
        )


def record_login_failure(key: str) -> None:
    _login_failures[key].append(time.time())


def clear_login_failures(key: str) -> None:
    _login_failures.pop(key, None)


def hash_password(plain_password: str) -> str:
    """Hash a password using bcrypt with a fresh salt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plain password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user: dict) -> tuple[str, str, datetime]:
    """Generate a signed JWT access token and return (token, jti, expires_at)."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.JWT_EXPIRY_MINUTES)
    jti = str(uuid.uuid4())
    payload = {
        "sub": user["user_id"],
        "role": user["role"],
        "email": user["email"],
        "jti": jti,
        "iat": int(now.timestamp()),
        "iat_precise": now.timestamp(),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, jti, expires_at


def _resolved_samesite(settings) -> str:
    raw = (settings.COOKIE_SAMESITE or "lax").strip().lower()
    if settings.COOKIE_SECURE and raw == "lax":
        # Cross-origin HTTPS deployments (e.g. Vercel frontend -> Render backend) require SameSite=None
        return "none"
    return raw if raw in {"lax", "strict", "none"} else "lax"


def set_auth_cookies(response: Response, token: str) -> str:
    """Set HttpOnly JWT session cookie and matching CSRF token cookie."""
    settings = get_settings()
    csrf_token = secrets.token_urlsafe(24)
    max_age = settings.JWT_EXPIRY_MINUTES * 60
    samesite = _resolved_samesite(settings)
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=samesite,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite=samesite,
        max_age=max_age,
        path="/",
    )
    return csrf_token


def clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    samesite = _resolved_samesite(settings)
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/", secure=settings.COOKIE_SECURE, samesite=samesite)
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/", secure=settings.COOKIE_SECURE, samesite=samesite)


def decode_and_validate_token(token: str, db: Database) -> dict:
    """Validate JWT signature, expiration, and revocation state."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please log in again.",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        )

    jti = payload.get("jti")
    if jti and db.revoked_tokens.find_one({"jti": jti}):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been logged out. Please sign in again.",
        )
    return payload


def sanitize_user(user_doc: dict) -> dict:
    """Remove sensitive fields before returning a user object."""
    clean = {k: v for k, v in user_doc.items() if k not in {"_id", "password_hash"}}
    if "full_name" not in clean and "name" in clean:
        clean["full_name"] = clean["name"]
    if "name" not in clean and "full_name" in clean:
        clean["name"] = clean["full_name"]
    if "registration_number" not in clean and "roll_number" in clean:
        clean["registration_number"] = clean["roll_number"]
    return clean


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Database = Depends(get_db),
) -> dict:
    """Resolve and authenticate the current user from Bearer JWT or HttpOnly Cookie (+ CSRF check)."""
    raw_token: str | None = None
    via_cookie = False

    if credentials and credentials.credentials:
        raw_token = credentials.credentials
    elif request.cookies.get(AUTH_COOKIE_NAME):
        raw_token = request.cookies.get(AUTH_COOKIE_NAME)
        via_cookie = True

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please log in to continue.",
        )

    # Double-submit CSRF check for state-changing cookie-authenticated browser requests
    if via_cookie and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        cookie_csrf = request.cookies.get(CSRF_COOKIE_NAME)
        header_csrf = request.headers.get(CSRF_HEADER_NAME)
        if not cookie_csrf or not header_csrf or cookie_csrf != header_csrf:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF validation failed. Refresh the page and try again.",
            )

    payload = decode_and_validate_token(raw_token, db)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload.",
        )

    user = db.users.find_one({"user_id": user_id})
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found.",
        )

    # Reject sessions issued prior to password reset / forced invalidation
    tokens_valid_after = user.get("tokens_valid_after")
    token_iat = payload.get("iat_precise") or payload.get("iat")
    if tokens_valid_after is not None and token_iat is not None and float(token_iat) <= float(tokens_valid_after):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session invalidated after security update. Please log in again.",
        )

    if user.get("account_status", "active") != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive or suspended. Please contact an administrator.",
        )

    settings = get_settings()
    if settings.EMAIL_VERIFICATION_REQUIRED and not user.get("email_verified", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email address is not verified. Please verify your email before accessing this resource.",
        )

    clean = sanitize_user(user)
    clean["_token_jti"] = payload.get("jti")
    clean["_token_exp"] = payload.get("exp")
    return clean


def require_roles(allowed_roles: Iterable[str]) -> Callable:
    """Dependency factory enforcing Role-Based Access Control on endpoints."""
    allowed = set(allowed_roles)

    def _checker(current_user: dict = Depends(get_current_user)) -> dict:
        if current_user.get("role") not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: your role does not have permission for this operation.",
            )
        return current_user

    return _checker
