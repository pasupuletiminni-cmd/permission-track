"""Transactional Email Delivery Program for Permission Track.

Supports:
1. SMTP (Gmail App Password, Outlook/Office 365, institutional SMTP servers)
2. Resend HTTPS API (RESEND_API_KEY)
3. Brevo HTTPS API (BREVO_API_KEY)

Never logs passwords, API keys, or verification tokens.
"""

import base64
from email.message import EmailMessage
import html as html_lib
import logging
import smtplib
from typing import Optional
import httpx

from config import get_settings

logger = logging.getLogger("permission_track.email")


def _resolve_active_provider(settings) -> str:
    mode = (settings.EMAIL_PROVIDER or "auto").strip().lower()
    has_resend = bool((settings.RESEND_API_KEY or "").strip())
    has_brevo = bool((settings.BREVO_API_KEY or "").strip())
    has_smtp = bool((settings.SMTP_HOST or "").strip() and (settings.SMTP_FROM_EMAIL or settings.SMTP_USER or "").strip())

    if mode == "resend":
        return "resend" if has_resend else "none"
    if mode == "brevo":
        return "brevo" if has_brevo else "none"
    if mode == "smtp":
        return "smtp" if has_smtp else "none"

    if has_smtp:
        return "smtp"
    if has_resend:
        return "resend"
    if has_brevo:
        return "brevo"
    return "none"


def get_email_delivery_status(settings=None) -> dict:
    """Return non-secret configuration diagnostics for the configured email delivery service."""
    cfg = settings or get_settings()
    provider = _resolve_active_provider(cfg)
    if provider == "smtp":
        sender = (cfg.SMTP_FROM_EMAIL or cfg.SMTP_USER or "").strip()
        return {
            "configured": True,
            "provider": f"SMTP ({cfg.SMTP_HOST}:{cfg.SMTP_PORT})",
            "sender": sender,
            "message": f"Real email delivery ready via SMTP ({cfg.SMTP_HOST}).",
        }
    if provider == "resend":
        sender = (cfg.RESEND_FROM_EMAIL or cfg.SMTP_FROM_EMAIL or "onboarding@resend.dev").strip()
        return {
            "configured": True,
            "provider": "Resend API",
            "sender": sender,
            "message": "Real email delivery ready via Resend API.",
        }
    if provider == "brevo":
        sender = (cfg.BREVO_FROM_EMAIL or cfg.SMTP_FROM_EMAIL or "").strip()
        if not sender:
            return {
                "configured": False,
                "provider": "Brevo API (sender missing)",
                "sender": "",
                "message": "Set BREVO_FROM_EMAIL alongside BREVO_API_KEY in backend/.env.",
            }
        return {
            "configured": True,
            "provider": "Brevo API",
            "sender": sender,
            "message": "Real email delivery ready via Brevo API.",
        }

    return {
        "configured": False,
        "provider": None,
        "sender": "",
        "message": (
            "Email delivery credentials are not configured. Set Gmail/Campus SMTP "
            "(SMTP_HOST, SMTP_USER, SMTP_PASSWORD, SMTP_FROM_EMAIL) or RESEND_API_KEY / BREVO_API_KEY "
            "in backend/.env (or run python setup_email.py)."
        ),
    }


def build_verification_email(
    *,
    full_name: str,
    email: str,
    role: str,
    identifier_label: str,
    verify_link: str,
    expire_minutes: int,
    app_name: str = "Permission Track",
) -> tuple[str, str, str]:
    """Build subject, plain-text, and HTML verification/approval request email."""
    expire_text = f"{expire_minutes // 60} hours" if expire_minutes >= 120 else f"{expire_minutes} minutes"
    subject = f"{app_name} — Approve & Verify Your Email ({email})"
    text_body = (
        f"Hello {full_name},\n\n"
        f"Someone registered an account on {app_name} using this email address:\n"
        f"  Email: {email}\n"
        f"  Role: {role.upper()}\n"
        f"  ID: {identifier_label}\n\n"
        f"To confirm this email belongs to you and approve account activation, click or open:\n"
        f"{verify_link}\n\n"
        f"This single-use verification link expires in {expire_text}.\n"
        f"If you did not request this account, do NOT click the link and simply ignore this email.\n"
    )

    safe_name = html_lib.escape(full_name)
    safe_email = html_lib.escape(email)
    safe_role = html_lib.escape(role.upper())
    safe_id = html_lib.escape(identifier_label)
    safe_link = html_lib.escape(verify_link, quote=True)

    html_body = (
        f"<div style='font-family:Segoe UI,Arial,sans-serif;max-width:580px;margin:0 auto;"
        f"padding:28px;border:1px solid #bae6fd;border-radius:16px;background:#ffffff;color:#0f172a;'>"
        f"<div style='font-size:12px;font-weight:700;color:#0284c7;letter-spacing:0.06em;text-transform:uppercase;'>"
        f"{html_lib.escape(app_name)} · Identity Confirmation</div>"
        f"<h2 style='margin:8px 0 12px;color:#0f172a;'>Approve &amp; Verify Your Email Address</h2>"
        f"<p style='font-size:14px;line-height:1.6;color:#334155;'>Hello <strong>{safe_name}</strong>,</p>"
        f"<p style='font-size:14px;line-height:1.6;color:#334155;'>"
        f"Please confirm from your inbox that you own this email address so we can activate and grant "
        f"<strong>{safe_role}</strong> portal access for ID <strong>{safe_id}</strong> ({safe_email}).</p>"
        f"<p style='margin:24px 0;'>"
        f"<a href='{safe_link}' style='display:inline-block;padding:13px 24px;border-radius:10px;"
        f"background:#0d9488;color:#ffffff;font-weight:700;text-decoration:none;'>Approve &amp; Verify My Email</a></p>"
        f"<p style='font-size:12px;color:#64748b;line-height:1.5;'>"
        f"Or copy this link into your browser:<br/>"
        f"<a href='{safe_link}' style='color:#0284c7;word-break:break-all;'>{safe_link}</a></p>"
        f"<p style='font-size:12px;color:#64748b;margin-top:18px;border-top:1px solid #e2e8f0;padding-top:12px;'>"
        f"Single-use link valid for {expire_text}. If you did not sign up for {html_lib.escape(app_name)}, ignore this message."
        f"</p></div>"
    )
    return subject, text_body, html_body


def _smtp_login(server: smtplib.SMTP, host: str, user: str, raw_password: str) -> None:
    """Authenticate cleanly with SMTP, avoiding Python smtplib multi-method retry masking 535 errors."""
    user_clean = user.strip()
    pwd_clean = raw_password.replace(" ", "").strip() if "gmail" in host.lower() else raw_password
    server.ehlo_or_helo_if_needed()
    auth_methods = (server.esmtp_features.get("auth") or "").upper().split()
    if "PLAIN" in auth_methods:
        raw_plain = f"\0{user_clean}\0{pwd_clean}".encode("utf-8")
        encoded = base64.b64encode(raw_plain).decode("ascii")
        code, resp = server.docmd("AUTH", f"PLAIN {encoded}")
        if code != 235:
            raise smtplib.SMTPAuthenticationError(code, resp)
    else:
        server.login(user_clean, pwd_clean)


def _send_via_smtp(settings, to_email: str, subject: str, body_text: str, html_body: Optional[str]) -> dict:
    host = (settings.SMTP_HOST or "").strip()
    from_email = (settings.SMTP_FROM_EMAIL or settings.SMTP_USER or "").strip()

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{settings.APP_NAME} <{from_email}>"
    msg["To"] = to_email
    msg.set_content(body_text)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    use_ssl = bool(settings.SMTP_USE_SSL or int(settings.SMTP_PORT) == 465)

    try:
        if use_ssl:
            with smtplib.SMTP_SSL(host, int(settings.SMTP_PORT), timeout=15) as server:
                if settings.SMTP_USER and settings.SMTP_PASSWORD:
                    _smtp_login(server, host, settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, int(settings.SMTP_PORT), timeout=15) as server:
                if settings.SMTP_USE_TLS:
                    server.starttls()
                    server.ehlo()
                if settings.SMTP_USER and settings.SMTP_PASSWORD:
                    _smtp_login(server, host, settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)
        return {"sent": True, "status": "sent", "provider": "smtp", "detail": f"Email sent to {to_email}."}
    except smtplib.SMTPAuthenticationError:
        logger.error("SMTP authentication failed for host=%s.", host)
        return {
            "sent": False,
            "status": "failed",
            "provider": "smtp",
            "detail": "SMTP authentication failed. Check SMTP_USER and SMTP_PASSWORD (Gmail requires a 16-character App Password).",
        }
    except (smtplib.SMTPException, TimeoutError, OSError) as exc:
        logger.error("SMTP delivery error (%s) for host=%s.", type(exc).__name__, host)
        return {
            "sent": False,
            "status": "failed",
            "provider": "smtp",
            "detail": f"Unable to deliver email via SMTP ({type(exc).__name__}). Verify SMTP_HOST/PORT and internet access.",
        }


def _send_via_resend(settings, to_email: str, subject: str, body_text: str, html_body: Optional[str]) -> dict:
    from_email = (settings.RESEND_FROM_EMAIL or settings.SMTP_FROM_EMAIL or "onboarding@resend.dev").strip()
    payload: dict = {
        "from": f"{settings.APP_NAME} <{from_email}>",
        "to": [to_email],
        "subject": subject,
        "text": body_text,
    }
    if html_body:
        payload["html"] = html_body
    try:
        resp = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {settings.RESEND_API_KEY.strip()}", "Content-Type": "application/json"},
            json=payload,
            timeout=15.0,
        )
        if 200 <= resp.status_code < 300:
            return {"sent": True, "status": "sent", "provider": "resend", "detail": f"Email sent to {to_email} via Resend."}
        err_msg = resp.json().get("message") if "application/json" in resp.headers.get("content-type", "") else resp.text[:160]
        logger.error("Resend API error status=%s", resp.status_code)
        return {
            "sent": False,
            "status": "failed",
            "provider": "resend",
            "detail": f"Resend API rejected request (HTTP {resp.status_code}): {err_msg}",
        }
    except (httpx.HTTPError, OSError) as exc:
        logger.error("Resend network error: %s", type(exc).__name__)
        return {
            "sent": False,
            "status": "failed",
            "provider": "resend",
            "detail": f"Unable to reach Resend API ({type(exc).__name__}).",
        }


def _send_via_brevo(settings, to_email: str, subject: str, body_text: str, html_body: Optional[str]) -> dict:
    sender_email = (settings.BREVO_FROM_EMAIL or settings.SMTP_FROM_EMAIL or "").strip()
    if not sender_email:
        return {
            "sent": False,
            "status": "not_configured",
            "provider": "brevo",
            "detail": "BREVO_FROM_EMAIL is required alongside BREVO_API_KEY in backend/.env.",
        }
    payload: dict = {
        "sender": {"name": settings.APP_NAME, "email": sender_email},
        "to": [{"email": to_email}],
        "subject": subject,
        "textContent": body_text,
    }
    if html_body:
        payload["htmlContent"] = html_body
    try:
        resp = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": settings.BREVO_API_KEY.strip(), "Content-Type": "application/json"},
            json=payload,
            timeout=15.0,
        )
        if 200 <= resp.status_code < 300:
            return {"sent": True, "status": "sent", "provider": "brevo", "detail": f"Email sent to {to_email} via Brevo."}
        logger.error("Brevo API error status=%s", resp.status_code)
        return {
            "sent": False,
            "status": "failed",
            "provider": "brevo",
            "detail": f"Brevo API rejected request (HTTP {resp.status_code}). Check BREVO_API_KEY and verified sender.",
        }
    except (httpx.HTTPError, OSError) as exc:
        logger.error("Brevo network error: %s", type(exc).__name__)
        return {
            "sent": False,
            "status": "failed",
            "provider": "brevo",
            "detail": f"Unable to reach Brevo API ({type(exc).__name__}).",
        }


def send_email(
    to_email: str,
    subject: str,
    body_text: str,
    html_body: Optional[str] = None,
) -> dict:
    """Dispatch an email through the configured provider and return honest delivery telemetry."""
    settings = get_settings()
    provider = _resolve_active_provider(settings)
    if provider == "smtp":
        return _send_via_smtp(settings, to_email, subject, body_text, html_body)
    if provider == "resend":
        return _send_via_resend(settings, to_email, subject, body_text, html_body)
    if provider == "brevo":
        return _send_via_brevo(settings, to_email, subject, body_text, html_body)

    status_info = get_email_delivery_status(settings)
    logger.info("Email provider not configured; skipped sending '%s'.", subject)
    return {
        "sent": False,
        "status": "not_configured",
        "provider": None,
        "detail": status_info["message"],
    }
