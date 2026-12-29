import base64
import hashlib
import hmac
import io
import json
import secrets
import time
import uuid
from datetime import datetime, timezone
from typing import Optional
import pyotp
import qrcode
from pymongo.database import Database

from config import get_settings

GENESIS_HASH = "0" * 64


def compute_sha256_bytes(data: bytes) -> str:
    """Return hex SHA-256 digest for binary content."""
    return hashlib.sha256(data).hexdigest()


def compute_sha256_text(text: str) -> str:
    """Return hex SHA-256 digest for UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compute_audit_hash(prev_hash: str, app_id: str, actor_id: str, action: str, timestamp: str) -> str:
    """Compute SHA256(prev_hash + app_id + actor_id + action + timestamp)."""
    payload = f"{prev_hash}{app_id}{actor_id}{action}{timestamp}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _derive_encryption_keys(master_key: str) -> tuple[bytes, bytes]:
    enc_key = hashlib.sha256(f"enc:{master_key}".encode("utf-8")).digest()
    mac_key = hashlib.sha256(f"mac:{master_key}".encode("utf-8")).digest()
    qr_key = hashlib.sha256(f"qr:{master_key}".encode("utf-8")).digest()
    return enc_key, mac_key, qr_key


def generate_totp_secret() -> str:
    """Generate a random 32-byte Base32-encoded secret for RFC 6238 HMAC-SHA256 TOTP."""
    return pyotp.random_base32(length=32)


def protect_totp_secret(secret_b32: str) -> str:
    """Encrypt and MAC-authenticate a TOTP secret using the server master key."""
    settings = get_settings()
    enc_key, mac_key, _ = _derive_encryption_keys(settings.TOTP_MASTER_KEY)
    nonce = secrets.token_bytes(16)
    plaintext = secret_b32.encode("utf-8")
    stream = bytearray()
    counter = 0
    while len(stream) < len(plaintext):
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        stream.extend(block)
        counter += 1
    ciphertext = bytes(a ^ b for a, b in zip(plaintext, stream[: len(plaintext)]))
    tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(nonce + tag + ciphertext).decode("ascii")


def reveal_totp_secret(secret_reference: str) -> str:
    """Decrypt and authenticate a protected TOTP secret reference."""
    settings = get_settings()
    enc_key, mac_key, _ = _derive_encryption_keys(settings.TOTP_MASTER_KEY)
    raw = base64.urlsafe_b64decode(secret_reference.encode("ascii"))
    nonce, tag, ciphertext = raw[:16], raw[16:48], raw[48:]
    expected_tag = hmac.new(mac_key, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected_tag):
        raise ValueError("Secret reference integrity verification failed.")
    stream = bytearray()
    counter = 0
    while len(stream) < len(ciphertext):
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        stream.extend(block)
        counter += 1
    plaintext = bytes(a ^ b for a, b in zip(ciphertext, stream[: len(ciphertext)]))
    return plaintext.decode("utf-8")


def generate_totp_sha256(
    secret_b32: str,
    at_timestamp: Optional[int] = None,
    period: int = 30,
    digits: int = 6,
) -> tuple[str, int, int]:
    """
    Generate an RFC 6238 TOTP code via pyotp using HMAC-SHA256.
    Returns (code, remaining_seconds, time_step).
    """
    now = int(time.time()) if at_timestamp is None else int(at_timestamp)
    totp = pyotp.TOTP(secret_b32, digits=digits, digest=hashlib.sha256, interval=period)
    code = totp.at(now)
    remaining = period - (now % period)
    time_step = now // period
    return code, remaining, time_step


def verify_totp_sha256(
    secret_b32: str,
    submitted_code: str,
    at_timestamp: Optional[int] = None,
    valid_window: int = 1,
    period: int = 30,
) -> tuple[bool, Optional[int]]:
    """
    Verify a 6-digit RFC 6238 HMAC-SHA256 TOTP code using pyotp with small clock-drift tolerance.
    Returns (is_valid, matched_time_step).
    """
    if not submitted_code or not submitted_code.isdigit() or len(submitted_code) != 6:
        return False, None
    now = int(time.time()) if at_timestamp is None else int(at_timestamp)
    totp = pyotp.TOTP(secret_b32, digits=6, digest=hashlib.sha256, interval=period)
    base_step = now // period
    for delta in range(-valid_window, valid_window + 1):
        step = base_step + delta
        expected = totp.at(step * period)
        if hmac.compare_digest(expected, submitted_code):
            return True, step
    return False, None


def generate_signed_qr_token(
    *,
    pass_id: str,
    app_id: str,
    ttl_seconds: Optional[int] = None,
) -> tuple[str, int]:
    """
    Generate an opaque HMAC-SHA256 signed short-lived QR verification token.
    Never includes raw TOTP secrets, passwords, or unnecessary personal PII.
    """
    settings = get_settings()
    ttl = ttl_seconds or settings.QR_TOKEN_TTL_SECONDS
    now = int(time.time())
    exp = now + ttl
    payload = {
        "pid": pass_id,
        "aid": app_id,
        "nonce": secrets.token_hex(8),
        "iat": now,
        "exp": exp,
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode("ascii").rstrip("=")
    _, _, qr_key = _derive_encryption_keys(settings.TOTP_MASTER_KEY)
    sig = hmac.new(qr_key, payload_b64.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"PTQR1.{payload_b64}.{sig_b64}", exp


def verify_signed_qr_token(qr_token: str) -> tuple[str, Optional[dict]]:
    """
    Validate an opaque QR verification token.
    Returns (status_code, payload_dict_or_none) where status_code is 'VALID', 'EXPIRED', or 'INVALID'.
    """
    settings = get_settings()
    try:
        parts = qr_token.strip().split(".")
        if len(parts) != 3 or parts[0] != "PTQR1":
            return "INVALID", None
        _, payload_b64, sig_b64 = parts
        _, _, qr_key = _derive_encryption_keys(settings.TOTP_MASTER_KEY)
        expected_sig = hmac.new(qr_key, payload_b64.encode("ascii"), hashlib.sha256).digest()
        expected_sig_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
        if not hmac.compare_digest(expected_sig_b64, sig_b64):
            return "INVALID", None

        padded = payload_b64 + "=" * ((4 - len(payload_b64) % 4) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if int(time.time()) > int(payload.get("exp", 0)):
            return "EXPIRED", payload
        if not payload.get("pid") or not payload.get("aid"):
            return "INVALID", None
        return "VALID", payload
    except Exception:
        return "INVALID", None


def generate_qr_png_bytes(qr_token: str) -> bytes:
    """Generate a high-contrast QR code PNG image using Python's qrcode library."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=4,
    )
    qr.add_data(qr_token)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#000000", back_color="#FFFFFF")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_qr_data_url(qr_token: str) -> str:
    """Return a base64 PNG data URL for displaying backend-generated QR codes."""
    png_bytes = generate_qr_png_bytes(qr_token)
    encoded = base64.b64encode(png_bytes).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def append_audit_log(
    db: Database,
    *,
    app_id: str,
    actor_id: str,
    action: str,
    details: str = "",
) -> dict:
    """Append a SHA-256 linked tamper-evident audit entry for the application chain."""
    last_entry = db.audit_logs.find_one(
        {"app_id": app_id},
        sort=[("sequence", -1)],
    )
    prev_hash = last_entry["curr_hash"] if last_entry else GENESIS_HASH
    sequence = (last_entry["sequence"] + 1) if last_entry else 1
    timestamp = datetime.now(timezone.utc).isoformat()
    curr_hash = compute_audit_hash(prev_hash, app_id, actor_id, action, timestamp)

    doc = {
        "log_id": f"LOG-{uuid.uuid4().hex[:12].upper()}",
        "sequence": sequence,
        "app_id": app_id,
        "actor_id": actor_id,
        "action": action,
        "details": details,
        "timestamp": timestamp,
        "prev_hash": prev_hash,
        "curr_hash": curr_hash,
    }
    db.audit_logs.insert_one(doc)
    doc.pop("_id", None)
    return doc


def verify_audit_chain(db: Database, app_id: str) -> dict:
    """Recalculate all SHA-256 hashes in an application's audit chain and report integrity."""
    entries = list(db.audit_logs.find({"app_id": app_id}, {"_id": 0}).sort("sequence", 1))
    if not entries:
        return {
            "app_id": app_id,
            "valid": True,
            "entries_checked": 0,
            "broken_at_sequence": None,
            "broken_log_id": None,
            "message": "No audit entries recorded yet for this identifier.",
            "note": (
                "Tamper-evident SHA-256 linked audit trail. Note: hash chaining detects partial "
                "alterations but is not immutable if an attacker has full database write control."
            ),
        }

    expected_prev = GENESIS_HASH
    for idx, entry in enumerate(entries):
        if entry.get("prev_hash") != expected_prev:
            return {
                "app_id": app_id,
                "valid": False,
                "entries_checked": idx + 1,
                "broken_at_sequence": entry.get("sequence"),
                "broken_log_id": entry.get("log_id"),
                "message": (
                    f"Chain linkage mismatch at sequence {entry.get('sequence')} "
                    f"(log {entry.get('log_id')}): prev_hash does not match preceding entry."
                ),
                "note": "Tamper-evident SHA-256 linked audit trail.",
            }
        recalculated = compute_audit_hash(
            entry["prev_hash"],
            entry["app_id"],
            entry["actor_id"],
            entry["action"],
            entry["timestamp"],
        )
        if not hmac.compare_digest(recalculated, entry.get("curr_hash", "")):
            return {
                "app_id": app_id,
                "valid": False,
                "entries_checked": idx + 1,
                "broken_at_sequence": entry.get("sequence"),
                "broken_log_id": entry.get("log_id"),
                "message": (
                    f"Tampering detected at sequence {entry.get('sequence')} "
                    f"(log {entry.get('log_id')}): stored curr_hash does not match recalculated SHA-256."
                ),
                "note": "Tamper-evident SHA-256 linked audit trail.",
            }
        expected_prev = entry["curr_hash"]

    return {
        "app_id": app_id,
        "valid": True,
        "entries_checked": len(entries),
        "broken_at_sequence": None,
        "broken_log_id": None,
        "message": f"All {len(entries)} audit log entries verified intact with valid SHA-256 hash linkage.",
        "note": (
            "Tamper-evident SHA-256 linked audit trail. Note: hash chaining detects partial "
            "alterations but is not immutable if an attacker has full database write control."
        ),
    }
