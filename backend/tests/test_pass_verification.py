import time
from database import get_db
from routes.pass_routes import reset_rate_limiter
from services.crypto_service import generate_signed_qr_token, generate_totp_sha256, reveal_totp_secret
from tests.conftest import auth_headers, login_as


def test_qr_verification_entry_exit_and_replay_protection(client):
    stu_tok = login_as(client, "aarav.student@campus.edu", "Student@123", "student")
    guard_tok = login_as(client, "guard@campus.edu", "Guard@123", "verifier")

    pass_res = client.get("/pass/PT-2026-0001", headers=auth_headers(stu_tok))
    assert pass_res.status_code == 200
    data = pass_res.json()
    assert data["qr_token"].startswith("PTQR1.")
    assert data["qr_image_data_url"].startswith("data:image/png;base64,")
    assert "secret_reference" not in data

    # Verify backend PNG QR image endpoint renders genuine PNG generated via qrcode library
    qr_img_res = client.get("/pass/PT-2026-0001/qr-image", headers=auth_headers(stu_tok))
    assert qr_img_res.status_code == 200
    assert qr_img_res.headers["content-type"] == "image/png"
    assert qr_img_res.content.startswith(b"\x89PNG\r\n\x1a\n")

    # Wrong checkpoint venue rejected
    wrong_venue = client.post(
        "/verify-pass",
        headers=auth_headers(guard_tok),
        json={"qr_token": data["qr_token"], "expected_venue": "Main Auditorium", "action": "CHECK_IN"},
    )
    assert wrong_venue.status_code == 403
    assert "Venue mismatch" in wrong_venue.json()["detail"]

    # Check in via QR token with matching venue
    ok_qr = client.post(
        "/verify-pass",
        headers=auth_headers(guard_tok),
        json={"qr_token": data["qr_token"], "expected_venue": "Sagara AI Lab", "action": "CHECK_IN"},
    )
    assert ok_qr.status_code == 200
    assert ok_qr.json()["verification_status"] == "VALID"
    assert ok_qr.json()["pass_details"]["request_status"] == "CHECKED_IN"

    # Reused one-time CHECK_IN blocked -> ALREADY USED (409)
    replay_qr = client.post(
        "/verify-pass",
        headers=auth_headers(guard_tok),
        json={"qr_token": data["qr_token"], "action": "CHECK_IN"},
    )
    assert replay_qr.status_code == 409
    assert "ALREADY USED" in replay_qr.json()["detail"]

    # Guard records CHECK_OUT exit via QR
    out_qr = client.post(
        "/verify-pass",
        headers=auth_headers(guard_tok),
        json={"qr_token": data["qr_token"], "action": "CHECK_OUT"},
    )
    assert out_qr.status_code == 200
    assert out_qr.json()["pass_details"]["status"] == "CHECKED_OUT"

    # Confirm verification attempts saved in MongoDB verification_records
    db = get_db()
    assert db.verification_records.count_documents({"app_id": "PT-2026-0001"}) >= 4


def test_invalid_expired_unapproved_and_revoked_qr_and_totp(client):
    stu_tok = login_as(client, "aarav.student@campus.edu", "Student@123", "student")
    guard_tok = login_as(client, "guard@campus.edu", "Guard@123", "verifier")
    admin_tok = login_as(client, "admin@campus.edu", "Admin@123", "hod_admin")
    db = get_db()

    # 1. Unauthorized user (student) cannot call /verify-pass or /verify-pass/history -> 403
    assert (
        client.post(
            "/verify-pass",
            headers=auth_headers(stu_tok),
            json={"app_id": "PT-2026-0001", "code": "123456"},
        ).status_code
        == 403
    )
    assert client.get("/verify-pass/history", headers=auth_headers(stu_tok)).status_code == 403

    # 2. Invalid QR signature -> 400
    bad_qr = client.post(
        "/verify-pass",
        headers=auth_headers(guard_tok),
        json={"qr_token": "PTQR1.tampered.sig"},
    )
    assert bad_qr.status_code == 400

    # 2b. Scheduled past date rejected as EXPIRED
    db.permission_requests.update_one({"app_id": "PT-2026-0001"}, {"$set": {"date": "2020-01-01"}})
    past_qr = client.get("/pass/PT-2026-0001", headers=auth_headers(stu_tok)).json()["qr_token"]
    past_res = client.post(
        "/verify-pass",
        headers=auth_headers(guard_tok),
        json={"qr_token": past_qr},
    )
    assert past_res.status_code == 400
    assert "EXPIRED" in past_res.json()["detail"]
    db.permission_requests.update_one({"app_id": "PT-2026-0001"}, {"$set": {"date": "2099-12-30"}})

    # 2. Expired QR token -> 400
    pass_doc = db.digital_passes.find_one({"app_id": "PT-2026-0001"})
    exp_qr_tok, _ = generate_signed_qr_token(pass_id=pass_doc["pass_id"], app_id="PT-2026-0001", ttl_seconds=-10)
    exp_qr = client.post(
        "/verify-pass",
        headers=auth_headers(guard_tok),
        json={"qr_token": exp_qr_tok},
    )
    assert exp_qr.status_code == 400
    assert "EXPIRED" in exp_qr.json()["detail"]

    # 3. Unapproved application -> NOT APPROVED (403)
    unapp = client.post(
        "/verify-pass",
        headers=auth_headers(guard_tok),
        json={"app_id": "PT-2026-0003", "code": "123456"},
    )
    assert unapp.status_code == 403
    assert "NOT APPROVED" in unapp.json()["detail"]

    # 4. Expired TOTP (120s ago, outside +/-1 tolerance) & Invalid TOTP
    secret = reveal_totp_secret(pass_doc["secret_reference"])
    expired_code, _, _ = generate_totp_sha256(secret, at_timestamp=int(time.time()) - 120)
    assert (
        client.post(
            "/verify-pass",
            headers=auth_headers(guard_tok),
            json={"app_id": "PT-2026-0001", "code": expired_code},
        ).status_code
        == 400
    )

    # 5. Revoked pass rejected (reset failure counter so rate limiter doesn't mask 403)
    reset_rate_limiter()
    rev = client.post("/pass/PT-2026-0001/revoke", headers=auth_headers(admin_tok))
    assert rev.status_code == 200
    assert rev.json()["status"] == "REVOKED"

    live_totp = client.get("/pass/PT-2026-0001/totp", headers=auth_headers(stu_tok)).json()["code"]
    rev_check = client.post(
        "/verify-pass",
        headers=auth_headers(guard_tok),
        json={"app_id": "PT-2026-0001", "code": live_totp},
    )
    assert rev_check.status_code == 403
    assert "REVOKED" in rev_check.json()["detail"]


def test_verify_pass_rate_limiting_blocks_brute_force(client):
    guard_tok = login_as(client, "guard@campus.edu", "Guard@123", "verifier")
    for idx in range(5):
        res = client.post(
            "/verify-pass",
            headers=auth_headers(guard_tok),
            json={"app_id": "PT-2026-0001", "code": f"12345{idx}"},
        )
        assert res.status_code in {400, 404}
    blocked = client.post(
        "/verify-pass",
        headers=auth_headers(guard_tok),
        json={"app_id": "PT-2026-0001", "code": "999998"},
    )
    assert blocked.status_code == 429
