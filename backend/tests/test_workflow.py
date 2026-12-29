from tests.conftest import auth_headers, login_as, make_pdf


def test_full_multilevel_workflow_and_locked_editing_blocked(client):
    stu_tok = login_as(client, "aarav.student@campus.edu", "Student@123", "student")
    fac_tok = login_as(client, "priya.faculty@campus.edu", "Faculty@123", "faculty")
    hod_tok = login_as(client, "rajesh.hod@campus.edu", "Hod@123", "hod_admin")

    draft = client.post(
        "/requests",
        headers=auth_headers(stu_tok),
        json={
            "category": "Lab Access",
            "venue": "Sagara AI Lab",
            "date": "2026-12-30",
            "start_time": "14:00",
            "end_time": "17:00",
            "short_reason": "AI Model Training",
            "detailed_description": "Training model weights for project.",
            "submit": False,
        },
    ).json()
    app_id = draft["app_id"]

    up = client.post(
        f"/requests/{app_id}/upload",
        headers=auth_headers(stu_tok),
        files={"file": ("lab_letter.pdf", make_pdf(), "application/pdf")},
    )
    assert up.status_code == 201

    sub = client.post(f"/requests/{app_id}/action", headers=auth_headers(stu_tok), json={"action": "SUBMIT"})
    assert sub.status_code == 200
    assert sub.json()["status"] == "SUBMITTED"
    assert sub.json()["assigned_role"] == "faculty"

    # Unauthorized approval attempt by HOD before Faculty clears Stage 1
    unauth = client.post(
        f"/requests/{app_id}/action",
        headers=auth_headers(hod_tok),
        json={"action": "APPROVE", "comments": "Skipping stage 1"},
    )
    assert unauth.status_code == 403

    # Faculty requests info
    bad_info = client.post(
        f"/requests/{app_id}/action",
        headers=auth_headers(fac_tok),
        json={"action": "REQUEST_INFO", "comments": ""},
    )
    assert bad_info.status_code == 400

    req_info = client.post(
        f"/requests/{app_id}/action",
        headers=auth_headers(fac_tok),
        json={"action": "REQUEST_INFO", "comments": "Please mention team member names."},
    )
    assert req_info.status_code == 200
    assert req_info.json()["status"] == "INFO_REQUESTED"

    upd = client.put(
        f"/requests/{app_id}",
        headers=auth_headers(stu_tok),
        json={"additional_info": "Team members: Aarav Sharma, Neha Rao"},
    )
    assert upd.status_code == 200

    resub = client.post(
        f"/requests/{app_id}/action",
        headers=auth_headers(stu_tok),
        json={"action": "RESUBMIT", "comments": "Added team roster."},
    )
    assert resub.status_code == 200
    assert resub.json()["status"] == "RESUBMITTED"

    s1 = client.post(
        f"/requests/{app_id}/action",
        headers=auth_headers(fac_tok),
        json={"action": "APPROVE", "comments": "Roster verified."},
    )
    assert s1.status_code == 200
    assert s1.json()["status"] == "UNDER_REVIEW"
    assert s1.json()["assigned_role"] == "hod"

    bad_fwd = client.post(
        f"/requests/{app_id}/action",
        headers=auth_headers(hod_tok),
        json={"action": "FORWARD", "comments": "Nowhere left"},
    )
    assert bad_fwd.status_code == 400

    final = client.post(
        f"/requests/{app_id}/action",
        headers=auth_headers(hod_tok),
        json={"action": "APPROVE", "comments": "Approved by HOD."},
    )
    assert final.status_code == 200
    final_data = final.json()
    assert final_data["status"] == "APPROVED"
    assert final_data["locked"] is True
    assert final_data["digital_pass"] is not None

    edit_locked = client.put(
        f"/requests/{app_id}",
        headers=auth_headers(stu_tok),
        json={"venue": "Tampered Venue"},
    )
    assert edit_locked.status_code == 403


def test_rejection_without_reason_returns_400(client):
    fac_tok = login_as(client, "priya.faculty@campus.edu", "Faculty@123", "faculty")
    res = client.post(
        "/requests/PT-2026-0003/action",
        headers=auth_headers(fac_tok),
        json={"action": "REJECT", "comments": "   "},
    )
    assert res.status_code == 400
    assert "reason" in res.json()["detail"].lower()
