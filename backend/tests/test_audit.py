from database import get_db
from tests.conftest import auth_headers, login_as


def test_audit_chain_integrity_and_tamper_detection(client):
    admin_tok = login_as(client, "admin@campus.edu", "Admin@123", "hod_admin")
    stu_tok = login_as(client, "aarav.student@campus.edu", "Student@123", "student")
    fac_tok = login_as(client, "priya.faculty@campus.edu", "Faculty@123", "faculty")

    assert client.get("/audit/PT-2026-0001/verify", headers=auth_headers(stu_tok)).status_code == 403
    assert client.get("/audit/PT-2026-0001/verify", headers=auth_headers(fac_tok)).status_code == 403

    ok = client.get("/audit/PT-2026-0001/verify", headers=auth_headers(admin_tok))
    assert ok.status_code == 200
    assert ok.json()["valid"] is True
    assert ok.json()["entries_checked"] >= 4

    db = get_db()
    db.audit_logs.update_one(
        {"app_id": "PT-2026-0001", "sequence": 2},
        {"$set": {"action": "TAMPERED_ACTION_NAME"}},
    )

    tampered = client.get("/audit/PT-2026-0001/verify", headers=auth_headers(admin_tok))
    assert tampered.status_code == 200
    body = tampered.json()
    assert body["valid"] is False
    assert body["broken_at_sequence"] == 2
    assert "tampering detected" in body["message"].lower()
