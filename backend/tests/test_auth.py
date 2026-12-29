from datetime import datetime, timedelta, timezone
import jwt
from config import get_settings
from tests.conftest import auth_headers, login_as


def test_student_registration_email_verification_and_unverified_login_block(client, monkeypatch):
    import email as email_pkg
    import re

    settings = get_settings()
    smtp_srv = _LocalTestSMTPServer()
    try:
        monkeypatch.setattr(settings, "SMTP_HOST", "127.0.0.1")
        monkeypatch.setattr(settings, "SMTP_PORT", smtp_srv.port)
        monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "noreply@campus.edu")
        monkeypatch.setattr(settings, "SMTP_USER", "")
        monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
        monkeypatch.setattr(settings, "SMTP_USE_TLS", False)
        monkeypatch.setattr(settings, "SMTP_USE_SSL", False)
        monkeypatch.setattr(settings, "FRONTEND_URL", "http://127.0.0.1:5174")

        reg = client.post(
            "/auth/register",
            json={
                "full_name": "Neha Rao",
                "email": "neha.rao@campus.edu",
                "registration_number": "CS23B199",
                "department": "CSE",
                "year": "3rd Year",
                "phone_number": "9876543219",
                "password": "Strong@Password1",
                "confirm_password": "Strong@Password1",
            },
        )
        assert reg.status_code == 201, reg.text
        body = reg.json()
        assert body["email_verified"] is False
        assert body["verification_required"] is True
        assert body["email_sent"] is True
        assert "dev_verification_token" not in body
        assert "dev_verification_link" not in body

        # Unverified email login MUST be blocked with 403
        unverified_login = client.post(
            "/auth/login",
            json={"identifier": "neha.rao@campus.edu", "password": "Strong@Password1", "portal": "student"},
        )
        assert unverified_login.status_code == 403
        assert "verify" in unverified_login.json()["detail"].lower()

        # Token must be obtained strictly from the email delivered to Neha's inbox
        assert len(smtp_srv.messages) == 1
        mime_msg = email_pkg.message_from_string(smtp_srv.messages[0]["raw"])
        text_body = ""
        for part in mime_msg.walk():
            if part.get_content_type() == "text/plain":
                text_body = part.get_payload(decode=True).decode("utf-8")
                break
        m = re.search(r"http://127\.0\.0\.1:5174/verify-email\?token=([A-Za-z0-9_-]+)", text_body)
        assert m is not None
        token = m.group(1)

        # Verify email and then log in successfully
        ver = client.post("/auth/verify-email", json={"token": token})
        assert ver.status_code == 200
        assert ver.json()["email_verified"] is True

        ok_login = client.post(
            "/auth/login",
            json={"identifier": "CS23B199", "password": "Strong@Password1", "portal": "student"},
        )
        assert ok_login.status_code == 200
        assert ok_login.json()["user"]["role"] == "student"
    finally:
        smtp_srv.close()


def test_duplicate_email_and_registration_number_rejected(client):
    # Duplicate email
    r1 = client.post(
        "/auth/register",
        json={
            "full_name": "Dup Email",
            "email": "aarav.student@campus.edu",
            "registration_number": "CS23B888",
            "department": "CSE",
            "password": "Strong@Password1",
            "confirm_password": "Strong@Password1",
        },
    )
    assert r1.status_code == 409

    # Duplicate registration number
    r2 = client.post(
        "/auth/register",
        json={
            "full_name": "Dup Reg",
            "email": "unique.student@campus.edu",
            "registration_number": "CS23B101",
            "department": "CSE",
            "password": "Strong@Password1",
            "confirm_password": "Strong@Password1",
        },
    )
    assert r2.status_code == 409


def test_unregistered_account_and_incorrect_password_messages(client):
    missing = client.post(
        "/auth/login",
        json={"identifier": "ghost@campus.edu", "password": "Password@123", "portal": "student"},
    )
    assert missing.status_code == 401
    assert missing.json()["detail"] == "No account found. Please create an account using Sign Up."

    bad_pw = client.post(
        "/auth/login",
        json={"identifier": "aarav.student@campus.edu", "password": "WrongPassword!", "portal": "student"},
    )
    assert bad_pw.status_code == 401
    assert bad_pw.json()["detail"] == "Incorrect password. Please try again."


def test_portal_mismatch_and_rbac_enforcement(client):
    # Student on faculty portal -> 403
    assert (
        client.post(
            "/auth/login",
            json={"identifier": "aarav.student@campus.edu", "password": "Student@123", "portal": "faculty"},
        ).status_code
        == 403
    )

    # Unauthenticated protected calls -> 401
    assert client.get("/auth/me").status_code == 401
    assert client.get("/requests/me").status_code == 401
    assert client.get("/admin/dashboard").status_code == 401

    # Student attempting admin access -> 403
    stu_tok = login_as(client, "aarav.student@campus.edu", "Student@123", "student")
    assert client.get("/admin/dashboard", headers=auth_headers(stu_tok)).status_code == 403
    assert client.get("/admin/workflows", headers=auth_headers(stu_tok)).status_code == 403


def test_student_cannot_self_register_as_admin_and_invite_provisioning_works(client):
    # Public attempt to claim admin role -> 403
    res = client.post(
        "/auth/register",
        json={
            "full_name": "Rogue Admin",
            "email": "rogue@campus.edu",
            "registration_number": "CS999",
            "department": "CSE",
            "password": "Strong@Password1",
            "confirm_password": "Strong@Password1",
            "role": "admin",
        },
    )
    assert res.status_code == 403

    # Admin issues single-use faculty invitation code
    admin_tok = login_as(client, "admin@campus.edu", "Admin@123", "hod_admin")
    inv_res = client.post(
        "/admin/invitations",
        headers=auth_headers(admin_tok),
        json={"role": "faculty", "department": "CSE", "designation": "Assistant Professor"},
    )
    assert inv_res.status_code == 201
    invite_code = inv_res.json()["invitation"]["invitation_code"]

    # Staff registers with invite code (even if client sends role='admin', backend assigns 'faculty')
    staff_reg = client.post(
        "/auth/register",
        json={
            "full_name": "Dr. Kavita Iyer",
            "email": "kavita.faculty@campus.edu",
            "employee_id": "EMP-FAC-909",
            "department": "CSE",
            "designation": "Assistant Professor",
            "password": "Strong@Password1",
            "confirm_password": "Strong@Password1",
            "invitation_code": invite_code,
            "role": "admin",
        },
    )
    assert staff_reg.status_code == 201
    assert staff_reg.json()["user"]["role"] == "faculty"


def test_expired_token_disabled_account_and_logout_session_invalidation(client):
    settings = get_settings()
    expired_jwt = jwt.encode(
        {
            "sub": "STU-2026-001",
            "role": "student",
            "email": "aarav.student@campus.edu",
            "jti": "expired-jti",
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=3)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    assert client.get("/auth/me", headers=auth_headers(expired_jwt)).status_code == 401

    # Logout invalidates session
    tok = login_as(client, "aarav.student@campus.edu", "Student@123", "student")
    assert client.get("/auth/me", headers=auth_headers(tok)).status_code == 200
    assert client.post("/auth/logout", headers=auth_headers(tok)).status_code == 200
    assert client.get("/auth/me", headers=auth_headers(tok)).status_code == 401

    # Suspended/disabled account login blocked
    admin_tok = login_as(client, "admin@campus.edu", "Admin@123", "hod_admin")
    client.patch(
        "/admin/users/STU-2026-001/status",
        headers=auth_headers(admin_tok),
        json={"account_status": "suspended"},
    )
    disabled_res = client.post(
        "/auth/login",
        json={"identifier": "aarav.student@campus.edu", "password": "Student@123", "portal": "student"},
    )
    assert disabled_res.status_code == 403


def test_cookie_csrf_protection_and_forgot_password_invalidates_prior_sessions(client):
    # Cookie-based browser login sets HttpOnly cookie & requires X-CSRF-Token on POST
    login_res = client.post(
        "/auth/login",
        json={"identifier": "aarav.student@campus.edu", "password": "Student@123", "portal": "student"},
    )
    assert login_res.status_code == 200
    csrf_tok = login_res.json()["csrf_token"]
    old_bearer = login_res.json()["access_token"]
    assert "pt_access_token" in login_res.cookies

    # Cookie-authenticated POST without X-CSRF-Token must be blocked (403)
    no_csrf = client.post(
        "/requests",
        json={
            "category": "Personal Reasons",
            "venue": "Main Block",
            "date": "2026-12-30",
            "start_time": "10:00",
            "end_time": "11:00",
            "short_reason": "CSRF Check",
            "detailed_description": "Testing CSRF guard.",
            "submit": False,
        },
    )
    assert no_csrf.status_code == 403

    # Cookie-authenticated POST WITH valid X-CSRF-Token succeeds (201)
    with_csrf = client.post(
        "/requests",
        headers={"X-CSRF-Token": csrf_tok},
        json={
            "category": "Personal Reasons",
            "venue": "Main Block",
            "date": "2026-12-30",
            "start_time": "10:00",
            "end_time": "11:00",
            "short_reason": "CSRF Check",
            "detailed_description": "Testing CSRF guard.",
            "submit": False,
        },
    )
    assert with_csrf.status_code == 201

    # Reset password flow should invalidate old tokens
    fp = client.post("/auth/forgot-password", json={"email": "aarav.student@campus.edu"})
    assert fp.status_code == 200
    reset_tok = fp.json()["dev_reset_token"]
    rp = client.post(
        "/auth/reset-password",
        json={
            "token": reset_tok,
            "new_password": "NewStrong@Password1",
            "confirm_password": "NewStrong@Password1",
        },
    )
    assert rp.status_code == 200

    # Prior token issued before password reset must be rejected
    assert client.get("/auth/me", headers=auth_headers(old_bearer)).status_code == 401


def test_login_rate_limiting_blocks_brute_force(client):
    for _ in range(5):
        res = client.post(
            "/auth/login",
            json={"identifier": "aarav.student@campus.edu", "password": "WrongPassword!", "portal": "student"},
        )
        assert res.status_code == 401
    blocked = client.post(
        "/auth/login",
        json={"identifier": "aarav.student@campus.edu", "password": "WrongPassword!", "portal": "student"},
    )
    assert blocked.status_code == 429


class _LocalTestSMTPServer:
    """Minimal RFC-5321 local SMTP capture server to verify genuine SMTP email dispatch."""

    def __init__(self):
        import socket
        import threading

        self.messages: list[dict] = []
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(5)
        self._sock.settimeout(0.2)
        self.port = self._sock.getsockname()[1]
        self._stop = False
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        while not self._stop:
            try:
                conn, _ = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with conn:
                conn.settimeout(2.0)
                conn.sendall(b"220 localhost SimpleSMTP\r\n")
                mail_from = ""
                rcpt_to: list[str] = []
                data_mode = False
                data_buf: list[bytes] = []
                buf = b""
                while True:
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    buf += chunk
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        line_stripped = line.rstrip(b"\r")
                        if data_mode:
                            if line_stripped == b".":
                                raw_msg = b"\r\n".join(data_buf)
                                self.messages.append(
                                    {"from": mail_from, "to": rcpt_to, "raw": raw_msg.decode("utf-8", errors="replace")}
                                )
                                data_mode = False
                                data_buf = []
                                conn.sendall(b"250 OK queued\r\n")
                            else:
                                data_buf.append(line_stripped)
                            continue
                        cmd = line_stripped.decode("utf-8", errors="replace")
                        upper = cmd.upper()
                        if upper.startswith("EHLO") or upper.startswith("HELO"):
                            conn.sendall(b"250-localhost\r\n250 OK\r\n")
                        elif upper.startswith("MAIL FROM:"):
                            mail_from = cmd[10:].strip()
                            conn.sendall(b"250 OK\r\n")
                        elif upper.startswith("RCPT TO:"):
                            rcpt_to.append(cmd[8:].strip())
                            conn.sendall(b"250 OK\r\n")
                        elif upper == "DATA":
                            data_mode = True
                            conn.sendall(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                        elif upper == "QUIT":
                            conn.sendall(b"221 Bye\r\n")
                            break
                        else:
                            conn.sendall(b"250 OK\r\n")

    def close(self):
        self._stop = True
        try:
            self._sock.close()
        except OSError:
            pass


def test_complete_email_verification_lifecycle_smtp_atomic_resend_and_expiry(client, monkeypatch):
    import email as email_pkg
    import re
    from concurrent.futures import ThreadPoolExecutor
    from database import get_db

    settings = get_settings()
    db = get_db()
    smtp_srv = _LocalTestSMTPServer()
    try:
        monkeypatch.setattr(settings, "SMTP_HOST", "127.0.0.1")
        monkeypatch.setattr(settings, "SMTP_PORT", smtp_srv.port)
        monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "noreply@campus.edu")
        monkeypatch.setattr(settings, "SMTP_USER", "")
        monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
        monkeypatch.setattr(settings, "SMTP_USE_TLS", False)
        monkeypatch.setattr(settings, "SMTP_USE_SSL", False)
        monkeypatch.setattr(settings, "FRONTEND_URL", "http://127.0.0.1:5174")

        # 1. Register new student
        reg = client.post(
            "/auth/register",
            json={
                "full_name": "Minni Pasupuleti",
                "email": "minni.student@campus.edu",
                "registration_number": "24L31A05V0",
                "department": "Computer Science & Engineering",
                "year": "3rd Year",
                "phone_number": "9876543210",
                "password": "Strong@Password1",
                "confirm_password": "Strong@Password1",
            },
        )
        assert reg.status_code == 201, reg.text
        body = reg.json()
        assert body["email_verified"] is False
        assert body["email_sent"] is True
        assert body["email_status"] == "sent"
        assert "dev_verification_token" not in body  # Must NOT leak raw token when email succeeded

        # 2. Confirm user is unverified and blocked from protected routes & login
        user_row = db.users.find_one({"email": "minni.student@campus.edu"})
        assert user_row is not None and user_row["email_verified"] is False
        assert client.get("/auth/me").status_code == 401
        blocked_login = client.post(
            "/auth/login",
            json={"identifier": "minni.student@campus.edu", "password": "Strong@Password1", "portal": "student"},
        )
        assert blocked_login.status_code == 403

        # 3. Extract real link & token from delivered SMTP email
        assert len(smtp_srv.messages) == 1
        mime_msg = email_pkg.message_from_string(smtp_srv.messages[0]["raw"])
        assert "minni.student@campus.edu" in mime_msg["To"]
        payload_text = ""
        for part in mime_msg.walk():
            if part.get_content_type() == "text/plain":
                payload_text = part.get_payload(decode=True).decode("utf-8")
                break
        m = re.search(r"http://127\.0\.0\.1:5174/verify-email\?token=([A-Za-z0-9_-]+)", payload_text)
        assert m is not None, f"Verification link missing in email: {payload_text}"
        token_1 = m.group(1)

        # Ensure raw token is NOT stored unhashed in MongoDB
        ev_doc = db.email_verifications.find_one({"user_id": user_row["user_id"], "used": False})
        assert ev_doc is not None
        assert ev_doc["token_hash"] != token_1
        assert ev_doc["email"] == "minni.student@campus.edu"

        # 4. Reject mismatched email association without consuming valid token
        wrong_email = client.post(
            "/auth/verify-email",
            json={"token": token_1, "email": "other.student@campus.edu"},
        )
        assert wrong_email.status_code == 400
        assert wrong_email.json()["error_code"] == "INVALID_TOKEN"
        assert db.users.find_one({"user_id": user_row["user_id"]})["email_verified"] is False

        # 5. Request resend verification email -> supersedes token_1 and delivers token_2
        resend = client.post("/auth/resend-verification", json={"email": "minni.student@campus.edu"})
        assert resend.status_code == 200, resend.text
        assert resend.json()["email_sent"] is True
        assert len(smtp_srv.messages) == 2

        mime_2 = email_pkg.message_from_string(smtp_srv.messages[1]["raw"])
        text_2 = ""
        for part in mime_2.walk():
            if part.get_content_type() == "text/plain":
                text_2 = part.get_payload(decode=True).decode("utf-8")
                break
        m2 = re.search(r"http://127\.0\.0\.1:5174/verify-email\?token=([A-Za-z0-9_-]+)", text_2)
        assert m2 is not None
        token_2 = m2.group(1)
        assert token_2 != token_1

        # 6. Confirm old superseded token_1 cannot be used
        old_attempt = client.post("/auth/verify-email", json={"token": token_1})
        assert old_attempt.status_code == 400
        assert old_attempt.json()["error_code"] == "TOKEN_ALREADY_USED"

        # 7. Concurrent double-submit on valid token_2: atomic lock lets only 1 win
        def _hit():
            return client.post("/auth/verify-email", json={"token": token_2})

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_hit)
            f2 = pool.submit(_hit)
            r1, r2 = f1.result(), f2.result()
        codes = sorted([r1.status_code, r2.status_code])
        assert codes == [200, 400], f"Expected [200, 400] for concurrent verify, got {codes}"

        # 8. Account verified -> login and protected endpoint work
        ok_login = client.post(
            "/auth/login",
            json={"identifier": "24L31A05V0", "password": "Strong@Password1", "portal": "student"},
        )
        assert ok_login.status_code == 200
        jwt_tok = ok_login.json()["access_token"]
        assert client.get("/auth/me", headers=auth_headers(jwt_tok)).status_code == 200

        # 9. Replay used token -> rejected safely
        replay = client.post("/auth/verify-email", json={"token": token_2})
        assert replay.status_code == 400
        assert replay.json()["error_code"] == "TOKEN_ALREADY_USED"
    finally:
        smtp_srv.close()


def test_expired_token_invalid_link_missing_smtp_and_resend_rate_limit(client, monkeypatch):
    import email as email_pkg
    import re
    from database import get_db

    db = get_db()
    settings = get_settings()

    # Register with unconfigured email provider -> saved unverified, NO token leaked in API response, honest email_sent=False
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "")
    monkeypatch.setattr(settings, "RESEND_API_KEY", "")
    monkeypatch.setattr(settings, "BREVO_API_KEY", "")
    assert client.get("/auth/email-status").json()["configured"] is False

    reg = client.post(
        "/auth/register",
        json={
            "full_name": "Kiran Patel",
            "email": "kiran.patel@campus.edu",
            "registration_number": "CS23B777",
            "department": "CSE",
            "password": "Strong@Password1",
            "confirm_password": "Strong@Password1",
        },
    )
    assert reg.status_code == 201
    reg_body = reg.json()
    assert reg_body["email_sent"] is False
    assert reg_body["email_status"] == "not_configured"
    assert "dev_verification_token" not in reg_body
    assert "dev_verification_link" not in reg_body

    # Resend without SMTP returns 503 honestly (rate limiter counts attempts)
    res_fail = client.post("/auth/resend-verification", json={"email": "kiran.patel@campus.edu"})
    assert res_fail.status_code == 503
    assert res_fail.json()["email_sent"] is False

    # Configure SMTP and resend -> delivers real email with clickable link, then test expiration
    smtp_srv = _LocalTestSMTPServer()
    try:
        monkeypatch.setattr(settings, "SMTP_HOST", "127.0.0.1")
        monkeypatch.setattr(settings, "SMTP_PORT", smtp_srv.port)
        monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "noreply@campus.edu")
        monkeypatch.setattr(settings, "SMTP_USE_TLS", False)
        monkeypatch.setattr(settings, "SMTP_USE_SSL", False)
        monkeypatch.setattr(settings, "FRONTEND_URL", "http://127.0.0.1:5174")

        assert client.get("/auth/email-status").json()["configured"] is True
        resend_ok = client.post("/auth/resend-verification", json={"email": "kiran.patel@campus.edu"})
        assert resend_ok.status_code == 200
        assert resend_ok.json()["email_sent"] is True

        mime_msg = email_pkg.message_from_string(smtp_srv.messages[0]["raw"])
        text_body = next(
            p.get_payload(decode=True).decode("utf-8")
            for p in mime_msg.walk()
            if p.get_content_type() == "text/plain"
        )
        token = re.search(r"http://127\.0\.0\.1:5174/verify-email\?token=([A-Za-z0-9_-]+)", text_body).group(1)

        # Force token expiration in DB
        db.email_verifications.update_many(
            {"email": "kiran.patel@campus.edu"},
            {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(minutes=5)}},
        )
        expired = client.post("/auth/verify-email", json={"token": token})
        assert expired.status_code == 410
        assert expired.json()["error_code"] == "TOKEN_EXPIRED"

        # Invalid random link / email pasted as token
        bad = client.post("/auth/verify-email", json={"token": "pasupuletiminnie@gmail.com"})
        assert bad.status_code == 400
        assert bad.json()["error_code"] == "INVALID_TOKEN"

        # 3rd resend allowed, 4th blocked by 429 rate limiter
        assert client.post("/auth/resend-verification", json={"email": "kiran.patel@campus.edu"}).status_code == 200
        rate_limited = client.post("/auth/resend-verification", json={"email": "kiran.patel@campus.edu"})
        assert rate_limited.status_code == 429
    finally:
        smtp_srv.close()

