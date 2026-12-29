import json
import httpx
from config import get_settings
from tests.conftest import auth_headers, login_as, make_pdf


def test_missing_required_document_rejected_on_submit(client):
    token = login_as(client, "aarav.student@campus.edu", "Student@123", "student")
    res = client.post(
        "/requests",
        headers=auth_headers(token),
        json={
            "category": "Events and Hackathons",
            "venue": "Main Auditorium",
            "date": "2026-12-30",
            "start_time": "09:00",
            "end_time": "17:00",
            "short_reason": "Tech Symposium",
            "detailed_description": "Attending regional coding symposium.",
            "submit": True,
        },
    )
    assert res.status_code == 400
    assert "supporting document" in res.json()["detail"].lower()


def test_invalid_file_type_and_fake_magic_bytes_rejected(client):
    token = login_as(client, "aarav.student@campus.edu", "Student@123", "student")
    draft = client.post(
        "/requests",
        headers=auth_headers(token),
        json={
            "category": "Lab Access",
            "venue": "Sagara AI Lab",
            "date": "2026-12-30",
            "start_time": "14:00",
            "end_time": "17:00",
            "short_reason": "AI Lab Work",
            "detailed_description": "Testing neural network pipeline.",
            "submit": False,
        },
    )
    assert draft.status_code == 201
    app_id = draft.json()["app_id"]

    bad_ext = client.post(
        f"/requests/{app_id}/upload",
        headers=auth_headers(token),
        files={"file": ("script.exe", b"MZbinary", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    bad_magic = client.post(
        f"/requests/{app_id}/upload",
        headers=auth_headers(token),
        files={"file": ("fake.pdf", b"not a real pdf", "application/pdf")},
    )
    assert bad_magic.status_code == 400


def test_duplicate_sha256_file_upload_flags_for_human_review(client):
    token = login_as(client, "aarav.student@campus.edu", "Student@123", "student")
    pdf_bytes = make_pdf("Aarav Sharma CS23B101 Sagara AI Lab 2026-12-30 Hackathon Team")

    d1 = client.post(
        "/requests",
        headers=auth_headers(token),
        json={
            "category": "Lab Access",
            "venue": "Sagara AI Lab",
            "date": "2026-12-30",
            "start_time": "14:00",
            "end_time": "17:00",
            "short_reason": "Hackathon Prep",
            "detailed_description": "Lab prep session 1.",
            "submit": False,
        },
    ).json()["app_id"]

    u1 = client.post(
        f"/requests/{d1}/upload",
        headers=auth_headers(token),
        files={"file": ("proof1.pdf", pdf_bytes, "application/pdf")},
    )
    assert u1.status_code == 201
    assert u1.json()["duplicate_detected"] is False

    d2 = client.post(
        "/requests",
        headers=auth_headers(token),
        json={
            "category": "Lab Access",
            "venue": "Sagara AI Lab",
            "date": "2026-12-31",
            "start_time": "14:00",
            "end_time": "17:00",
            "short_reason": "Hackathon Prep 2",
            "detailed_description": "Lab prep session 2.",
            "submit": False,
        },
    ).json()["app_id"]

    u2 = client.post(
        f"/requests/{d2}/upload",
        headers=auth_headers(token),
        files={"file": ("proof2.pdf", pdf_bytes, "application/pdf")},
    )
    assert u2.status_code == 201
    body2 = u2.json()
    assert body2["duplicate_detected"] is True
    assert d1 in body2["warning"]
    assert body2["document"]["verification_status"] == "Additional Verification Required"

    sub = client.post(
        f"/requests/{d2}/action",
        headers=auth_headers(token),
        json={"action": "SUBMIT"},
    )
    assert sub.status_code == 200
    assert sub.json()["status"] == "SUBMITTED"


def test_ai_missing_api_key_returns_clear_503_configuration_error(client):
    student_token = login_as(client, "aarav.student@campus.edu", "Student@123", "student")
    faculty_token = login_as(client, "priya.faculty@campus.edu", "Faculty@123", "faculty")

    st = client.get("/ai/status", headers=auth_headers(student_token))
    assert st.status_code == 200
    assert st.json()["configured"] is False

    sf = client.post(
        "/ai/smart-fill",
        headers=auth_headers(student_token),
        json={"prompt": "I need AI lab tomorrow from 2 PM to 5 PM."},
    )
    assert sf.status_code == 503
    assert "AI_CONFIG_MISSING" in sf.json()["detail"]

    pc = client.post(
        "/ai/proof-check",
        headers=auth_headers(faculty_token),
        json={"app_id": "PT-2026-0001"},
    )
    assert pc.status_code == 503
    assert "AI_CONFIG_MISSING" in pc.json()["detail"]


def test_ai_invalid_key_quota_and_network_error_handling(client, monkeypatch):
    from google import genai
    from google.genai import errors as genai_errors

    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "bad-key")
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")

    student_token = login_as(client, "aarav.student@campus.edu", "Student@123", "student")

    class _FakeInteractions:
        def create(self, *a, **kw):
            raise genai_errors.APIError(401, {"error": {"message": "API key not valid"}})

    class _FakeClient:
        def __init__(self, *a, **kw):
            self.interactions = _FakeInteractions()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(genai, "Client", _FakeClient)
    bad = client.post(
        "/ai/smart-fill",
        headers=auth_headers(student_token),
        json={"prompt": "Need lab access tomorrow"},
    )
    assert bad.status_code == 503
    assert "Invalid or unauthorized Gemini API key" in bad.json()["detail"]

    # Verify Groq quota 429 & network error 502 handling
    monkeypatch.setattr(settings, "GROQ_API_KEY", "bad-groq")
    monkeypatch.setattr(settings, "AI_PROVIDER", "groq")

    class _Resp429:
        status_code = 429
        def json(self):
            return {}

    monkeypatch.setattr(httpx, "post", lambda *a, **kw: _Resp429())
    quota = client.post(
        "/ai/smart-fill",
        headers=auth_headers(student_token),
        json={"prompt": "Need lab access tomorrow"},
    )
    assert quota.status_code == 429

    def raise_conn(*a, **kw):
        raise httpx.ConnectError("Network unreachable")

    monkeypatch.setattr(httpx, "post", raise_conn)
    net = client.post(
        "/ai/smart-fill",
        headers=auth_headers(student_token),
        json={"prompt": "Need lab access tomorrow"},
    )
    assert net.status_code == 502


def test_ai_structured_validation_timeout_and_invalid_json_handling(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-key-placeholder")
    monkeypatch.setattr(settings, "AI_PROVIDER", "groq")

    student_token = login_as(client, "aarav.student@campus.edu", "Student@123", "student")
    faculty_token = login_as(client, "priya.faculty@campus.edu", "Faculty@123", "faculty")

    # 1. Valid structured AI Smart-Fill & Proof Check responses
    class _FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    def mock_valid_post(*args, **kwargs):
        body = kwargs.get("json", {})
        user_msg = body["messages"][1]["content"]
        if "extracted_document_text" in user_msg:
            content = json.dumps(
                {
                    "summary": "Document matches student name and venue; date verified.",
                    "review_risk": "Low",
                    "matches": {"name": True, "date": True, "venue": True, "event": True},
                    "mismatch_warnings": [],
                    "missing_information": [],
                    "suggested_questions": [],
                }
            )
        else:
            content = json.dumps(
                {
                    "category": "Lab Access",
                    "venue": "Sagara AI Lab",
                    "date": "2026-12-30",
                    "start_time": "14:00",
                    "end_time": "17:00",
                    "short_reason": "College hackathon project",
                    "detailed_description": "Requesting Sagara AI Lab access for hackathon project.",
                    "required_documents": ["Team registration confirmation"],
                }
            )
        return _FakeResp(200, {"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr(httpx, "post", mock_valid_post)
    sf_ok = client.post(
        "/ai/smart-fill",
        headers=auth_headers(student_token),
        json={"prompt": "Need Sagara AI Lab tomorrow 2 PM to 5 PM for hackathon"},
    )
    assert sf_ok.status_code == 200
    assert sf_ok.json()["mode"] == "ai_live"
    assert sf_ok.json()["category"] == "Lab Access"

    pc_ok = client.post(
        "/ai/proof-check",
        headers=auth_headers(faculty_token),
        json={"app_id": "PT-2026-0001"},
    )
    assert pc_ok.status_code == 200
    assert pc_ok.json()["review_risk"] == "Low"

    # 2. Invalid JSON from AI -> HTTP 502
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **kw: _FakeResp(200, {"choices": [{"message": {"content": "not valid json"}}]}),
    )
    bad_ai = client.post(
        "/ai/smart-fill",
        headers=auth_headers(student_token),
        json={"prompt": "Need lab access tomorrow"},
    )
    assert bad_ai.status_code == 502

    # 3. API timeout -> HTTP 504
    def raise_timeout(*a, **kw):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(httpx, "post", raise_timeout)
    to_ai = client.post(
        "/ai/smart-fill",
        headers=auth_headers(student_token),
        json={"prompt": "Need lab access tomorrow"},
    )
    assert to_ai.status_code == 504
