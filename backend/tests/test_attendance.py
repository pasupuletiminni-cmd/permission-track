from database import get_db
from tests.conftest import auth_headers, login_as


def test_attendance_below_75_and_74_99_block_submission(client):
    token = login_as(client, "rohan.student@campus.edu", "Student@123", "student")
    elig = client.get("/attendance/me", headers=auth_headers(token))
    assert elig.status_code == 200
    assert elig.json()["attendance_pct"] == 68.0
    assert elig.json()["eligible"] is False

    res = client.post(
        "/requests",
        headers=auth_headers(token),
        json={
            "category": "Personal Reasons",
            "venue": "Main Block",
            "date": "2026-12-30",
            "start_time": "10:00",
            "end_time": "12:00",
            "short_reason": "Routine outing",
            "detailed_description": "Requesting permission despite low attendance.",
            "submit": True,
        },
    )
    assert res.status_code == 403
    assert "below the mandatory 75% requirement" in res.json()["detail"]

    # Boundary check: 74.99% (7499 / 10000) MUST still be blocked
    admin_token = login_as(client, "admin@campus.edu", "Admin@123", "hod_admin")
    imp = client.post(
        "/attendance/import",
        headers=auth_headers(admin_token),
        files={"file": ("boundary.csv", b"roll_number,present_days,total_days\nCS23B102,7499,10000\n", "text/csv")},
    )
    assert imp.status_code == 200
    elig_7499 = client.get("/attendance/me", headers=auth_headers(token))
    assert elig_7499.json()["attendance_pct"] == 74.99
    assert elig_7499.json()["eligible"] is False

    blocked_7499 = client.post(
        "/requests",
        headers=auth_headers(token),
        json={
            "category": "Personal Reasons",
            "venue": "Main Block",
            "date": "2026-12-30",
            "start_time": "10:00",
            "end_time": "12:00",
            "short_reason": "Boundary test",
            "detailed_description": "Testing 74.99 boundary rejection.",
            "submit": True,
        },
    )
    assert blocked_7499.status_code == 403


def test_attendance_equal_to_75_is_eligible(client):
    admin_token = login_as(client, "admin@campus.edu", "Admin@123", "hod_admin")
    csv_content = b"roll_number,present_days,total_days\nCS23B102,75,100\n"
    imp = client.post(
        "/attendance/import",
        headers=auth_headers(admin_token),
        files={"file": ("attendance.csv", csv_content, "text/csv")},
    )
    assert imp.status_code == 200
    assert imp.json()["imported"] == 1

    token = login_as(client, "rohan.student@campus.edu", "Student@123", "student")
    elig = client.get("/attendance/me", headers=auth_headers(token))
    assert elig.json()["attendance_pct"] == 75.0
    assert elig.json()["eligible"] is True

    res = client.post(
        "/requests",
        headers=auth_headers(token),
        json={
            "category": "Personal Reasons",
            "venue": "Counselor Office",
            "date": "2026-12-30",
            "start_time": "10:00",
            "end_time": "11:00",
            "short_reason": "Counseling meeting",
            "detailed_description": "Scheduled counseling appointment.",
            "submit": True,
        },
    )
    assert res.status_code == 201
    assert res.json()["status"] == "SUBMITTED"


def test_attendance_above_75_and_mid_workflow_drop_blocks_approval(client):
    student_token = login_as(client, "aarav.student@campus.edu", "Student@123", "student")
    faculty_token = login_as(client, "priya.faculty@campus.edu", "Faculty@123", "faculty")
    db = get_db()

    draft = client.post(
        "/requests",
        headers=auth_headers(student_token),
        json={
            "category": "Personal Reasons",
            "venue": "Academic Office",
            "date": "2026-12-30",
            "start_time": "11:00",
            "end_time": "12:00",
            "short_reason": "Transcript pickup",
            "detailed_description": "Collecting official academic transcript.",
            "submit": True,
        },
    )
    assert draft.status_code == 201
    app_id = draft.json()["app_id"]

    db.attendance_records.update_one(
        {"student_id": "STU-2026-001"},
        {"$set": {"present_days": 70, "total_days": 100, "attendance_pct": 70.0}},
    )

    approve_res = client.post(
        f"/requests/{app_id}/action",
        headers=auth_headers(faculty_token),
        json={"action": "APPROVE", "comments": "Trying to bypass"},
    )
    assert approve_res.status_code == 403
    assert "gatekeeper" in approve_res.json()["detail"].lower()


def test_csv_import_validation_rejects_bad_and_duplicate_rows(client):
    admin_token = login_as(client, "admin@campus.edu", "Admin@123", "hod_admin")
    csv_data = (
        b"roll_number,present_days,total_days\n"
        b"CS23B101,90,100\n"
        b"CS23B101,92,100\n"
        b"UNKNOWN99,80,100\n"
        b"CS23B102,110,100\n"
    )
    res = client.post(
        "/attendance/import",
        headers=auth_headers(admin_token),
        files={"file": ("daily.csv", csv_data, "text/csv")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["imported"] == 1
    assert body["rejected_count"] == 3
