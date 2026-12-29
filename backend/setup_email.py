"""Interactive & CLI Email Delivery Setup Program for Permission Track.

Configures real external email delivery in backend/.env (Gmail SMTP App Password,
Resend API, Brevo API, or Institutional SMTP) and tests live delivery.
"""

import argparse
from getpass import getpass
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import get_settings  # noqa: E402
from services.email_service import get_email_delivery_status, send_email  # noqa: E402


def _upsert_env(env_path: Path, updates: dict[str, str]) -> None:
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    seen: set[str] = set()
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in updates:
            new_lines.append(f"{key}={updates[key]}")
            seen.add(key)
        else:
            new_lines.append(line)
    for key, val in updates.items():
        if key not in seen:
            new_lines.append(f"{key}={val}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Configure and verify real email delivery for Permission Track.")
    parser.add_argument("--provider", choices=["gmail", "smtp", "resend", "brevo", "status"], help="Email provider")
    parser.add_argument("--email", help="Sender account email / SMTP username")
    parser.add_argument("--password", help="SMTP password or Gmail App Password (non-interactive)")
    parser.add_argument("--host", default="smtp.gmail.com", help="SMTP hostname (default: smtp.gmail.com)")
    parser.add_argument("--port", type=int, default=587, help="SMTP port (default: 587)")
    parser.add_argument("--api-key", help="Resend or Brevo API key")
    parser.add_argument("--from-email", help="From email address")
    parser.add_argument("--test-to", help="Recipient email address for live verification test")
    args = parser.parse_args()

    env_path = BACKEND_DIR / ".env"

    if args.provider == "status":
        print(get_email_delivery_status(get_settings()))
        return 0

    provider = args.provider
    if not provider:
        print("=== Permission Track Email Verification Setup ===")
        print("1) Gmail (smtp.gmail.com + 16-char App Password)")
        print("2) Custom / College SMTP Server")
        print("3) Resend API (HTTPS)")
        print("4) Brevo API (HTTPS)")
        print("5) Check current email configuration status")
        choice = input("Choose option [1-5]: ").strip()
        mapping = {"1": "gmail", "2": "smtp", "3": "resend", "4": "brevo", "5": "status"}
        provider = mapping.get(choice, "status")
        if provider == "status":
            print(get_email_delivery_status(get_settings()))
            return 0

    updates: dict[str, str] = {}
    if provider in {"gmail", "smtp"}:
        host = "smtp.gmail.com" if provider == "gmail" else (args.host or input("SMTP Host: ").strip())
        port = 587 if provider == "gmail" else (args.port or int(input("SMTP Port [587]: ").strip() or "587"))
        user = args.email or input("SMTP Login Email / Username: ").strip()
        pwd = args.password or getpass("SMTP Password / Gmail 16-char App Password: ").strip()
        from_email = args.from_email or user
        updates = {
            "EMAIL_PROVIDER": "smtp",
            "SMTP_HOST": host,
            "SMTP_PORT": str(port),
            "SMTP_USER": user,
            "SMTP_PASSWORD": pwd,
            "SMTP_FROM_EMAIL": from_email,
            "SMTP_USE_TLS": "false" if port == 465 else "true",
            "SMTP_USE_SSL": "true" if port == 465 else "false",
        }
    elif provider == "resend":
        key = args.api_key or getpass("Resend API Key (re_...): ").strip()
        from_email = args.from_email or input("Verified Sender Email [onboarding@resend.dev]: ").strip() or "onboarding@resend.dev"
        updates = {
            "EMAIL_PROVIDER": "resend",
            "RESEND_API_KEY": key,
            "RESEND_FROM_EMAIL": from_email,
        }
    elif provider == "brevo":
        key = args.api_key or getpass("Brevo API Key (xkeysib-...): ").strip()
        from_email = args.from_email or input("Verified Brevo Sender Email: ").strip()
        updates = {
            "EMAIL_PROVIDER": "brevo",
            "BREVO_API_KEY": key,
            "BREVO_FROM_EMAIL": from_email,
        }

    _upsert_env(env_path, updates)
    get_settings.cache_clear()
    settings = get_settings()
    status_info = get_email_delivery_status(settings)
    print("Saved configuration to backend/.env:", status_info)

    test_recipient = args.test_to or ("" if args.provider else input("Send live test email to (blank to skip): ").strip())
    if test_recipient:
        res = send_email(
            test_recipient,
            "Permission Track — Email Delivery Test",
            "Real email verification delivery from Permission Track succeeded.",
        )
        print("Live delivery result:", res)
        return 0 if res.get("sent") else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
