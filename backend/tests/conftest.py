"""Pytest configuration and isolated test database fixtures."""
from pathlib import Path
import shutil
import sys
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from auth import reset_login_rate_limiter
from config import get_settings
from database import get_client, set_db_override
from main import create_app
from routes.auth_routes import reset_resend_rate_limiter
from routes.pass_routes import reset_rate_limiter
from seed import build_sample_pdf, seed_demo_data


@pytest.fixture(scope="function")
def client(tmp_path, monkeypatch):
    """Provide an isolated FastAPI TestClient backed by a clean MongoDB test database."""
    test_db_name = "permission_track_test"
    settings = get_settings()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    monkeypatch.setattr(settings, "AI_PROVIDER", "auto")
    monkeypatch.setattr(settings, "EMAIL_VERIFICATION_REQUIRED", True)
    monkeypatch.setattr(settings, "SMTP_HOST", "")

    mongo_client = get_client()
    test_db = mongo_client[test_db_name]
    set_db_override(test_db)
    reset_rate_limiter()
    reset_login_rate_limiter()
    reset_resend_rate_limiter()
    seed_demo_data(reset=True)

    app = create_app()
    with TestClient(app) as tc:
        yield tc

    mongo_client.drop_database(test_db_name)
    set_db_override(None)
    if (tmp_path / "uploads").exists():
        shutil.rmtree(tmp_path / "uploads", ignore_errors=True)


def login_as(client: TestClient, identifier: str, password: str, portal: str) -> str:
    resp = client.post(
        "/auth/login",
        json={"identifier": identifier, "password": password, "portal": portal},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def make_pdf(text: str = "Aarav Sharma CS23B101 Sagara AI Lab 2026-12-30") -> bytes:
    return build_sample_pdf(text)
