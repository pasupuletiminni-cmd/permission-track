import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional
import httpx
from google import genai
from google.genai import errors as genai_errors
from pydantic import BaseModel, Field, ValidationError
from pymongo.database import Database

from config import get_settings
from schemas.ai_schema import (
    AttendanceAdviceResponse,
    ProofConsistencyResponse,
    RequestSummaryResponse,
    SmartFillResponse,
)
from services.attendance_adapter import evaluate_eligibility

logger = logging.getLogger("permission_track.ai")


class AIConfigurationError(Exception):
    """Raised when no real AI API key is configured for the selected provider."""


class AITimeoutError(Exception):
    """Raised when the upstream AI API request times out."""


class AIRateLimitError(Exception):
    """Raised when the upstream AI API returns HTTP 429 rate limit."""


class AIInvalidResponseError(Exception):
    """Raised when the upstream AI API returns invalid or malformed structured output."""


VALID_CATEGORIES = [
    "Events and Hackathons",
    "Lab Access",
    "Equipment Requests",
    "Sports Activities",
    "NSS / Student Activities",
    "Medical Reasons",
    "Academic Activities",
    "Personal Reasons",
    "Other",
]


class _SmartFillLLMOutput(BaseModel):
    category: str = Field(..., min_length=2)
    venue: str = Field(..., min_length=2)
    date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    short_reason: str = Field(..., min_length=3)
    detailed_description: str = Field(..., min_length=5)
    required_documents: list[str] = Field(default_factory=list)


class _ProofLLMOutput(BaseModel):
    summary: str = Field(..., min_length=5)
    review_risk: Literal["Low", "Medium", "High"]
    matches: dict
    mismatch_warnings: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)


class _SummaryLLMOutput(BaseModel):
    summary: str = Field(..., min_length=10)


SMART_FILL_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": VALID_CATEGORIES},
        "venue": {"type": "string"},
        "date": {"type": "string", "description": "YYYY-MM-DD"},
        "start_time": {"type": "string", "description": "HH:MM 24-hour"},
        "end_time": {"type": "string", "description": "HH:MM 24-hour"},
        "short_reason": {"type": "string"},
        "detailed_description": {"type": "string"},
        "required_documents": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "category",
        "venue",
        "date",
        "start_time",
        "end_time",
        "short_reason",
        "detailed_description",
        "required_documents",
    ],
}

PROOF_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "review_risk": {"type": "string", "enum": ["Low", "Medium", "High"]},
        "matches": {
            "type": "object",
            "properties": {
                "name": {"type": "boolean"},
                "date": {"type": "boolean"},
                "venue": {"type": "boolean"},
                "event": {"type": "boolean"},
            },
            "required": ["name", "date", "venue", "event"],
        },
        "mismatch_warnings": {"type": "array", "items": {"type": "string"}},
        "missing_information": {"type": "array", "items": {"type": "string"}},
        "suggested_questions": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "summary",
        "review_risk",
        "matches",
        "mismatch_warnings",
        "missing_information",
        "suggested_questions",
    ],
}

SUMMARY_JSON_SCHEMA = {
    "type": "object",
    "properties": {"summary": {"type": "string"}},
    "required": ["summary"],
}


def _resolve_provider() -> tuple[str, str, str]:
    """Return (provider_type, api_key, model_name) or raise AIConfigurationError."""
    settings = get_settings()
    provider = (settings.AI_PROVIDER or "auto").lower().strip()

    if provider == "gemini":
        if not settings.GEMINI_API_KEY:
            raise AIConfigurationError(
                "GEMINI_API_KEY is missing. Set GEMINI_API_KEY in backend/.env to enable AGENTIX AI."
            )
        return "gemini", settings.GEMINI_API_KEY, settings.GEMINI_MODEL

    if provider == "groq":
        if not settings.GROQ_API_KEY:
            raise AIConfigurationError(
                "GROQ_API_KEY is missing. Set GROQ_API_KEY in backend/.env to enable AGENTIX AI."
            )
        return "groq", settings.GROQ_API_KEY, settings.GROQ_MODEL

    if settings.GEMINI_API_KEY:
        return "gemini", settings.GEMINI_API_KEY, settings.GEMINI_MODEL
    if settings.GROQ_API_KEY:
        return "groq", settings.GROQ_API_KEY, settings.GROQ_MODEL

    raise AIConfigurationError(
        "AI provider key not configured. Add GEMINI_API_KEY or GROQ_API_KEY to backend/.env to use AGENTIX AI."
    )


def _call_llm_json(system_prompt: str, user_prompt: str, json_schema: Optional[dict] = None) -> tuple[dict, str]:
    """
    Invoke the configured real LLM API (Gemini Interactions API via google-genai or Groq REST)
    and return parsed JSON. Never fabricates mock responses.
    """
    provider_type, api_key, model_name = _resolve_provider()

    try:
        if provider_type == "groq":
            resp = httpx.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model_name,
                    "temperature": 0.1,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=15.0,
            )
            if resp.status_code == 429:
                raise AIRateLimitError("Groq AI rate limit reached. Please try again shortly.")
            if resp.status_code >= 400:
                raise AIInvalidResponseError(f"Groq AI API error (HTTP {resp.status_code}).")
            data = resp.json()
            raw_text = data["choices"][0]["message"]["content"]
            return json.loads(raw_text), f"Groq ({model_name})"

        # Gemini Interactions API via official google-genai SDK
        with genai.Client(api_key=api_key) as client:
            response_fmt: dict = {"type": "text", "mime_type": "application/json"}
            if json_schema:
                response_fmt["schema"] = json_schema

            interaction = client.interactions.create(
                model=model_name,
                system_instruction=system_prompt,
                input=user_prompt,
                store=False,
                generation_config={"temperature": 0.1},
                response_format=response_fmt,
                timeout=45.0,
            )
            raw_text = interaction.output_text
            if not raw_text:
                raise AIInvalidResponseError("Gemini returned an empty response.")
            return json.loads(raw_text), f"Gemini ({model_name})"

    except httpx.TimeoutException as exc:
        logger.warning("AI API request timed out: %s", exc)
        raise AITimeoutError("AI provider request timed out. Please retry.") from exc
    except genai_errors.APIError as exc:
        code = getattr(exc, "code", None)
        if code in {401, 403}:
            logger.warning("Gemini API authentication rejected (HTTP %s).", code)
            raise AIConfigurationError("Invalid or unauthorized Gemini API key. Check GEMINI_API_KEY in backend/.env.") from exc
        if code == 429:
            raise AIRateLimitError("Gemini API rate limit / quota exceeded. Please try again shortly.") from exc
        if code in {408, 504}:
            raise AITimeoutError("Gemini API request timed out. Please retry.") from exc
        logger.warning("Gemini API error (%s).", code)
        raise AIInvalidResponseError(f"Gemini API error (HTTP {code}).") from exc
    except (AIConfigurationError, AITimeoutError, AIRateLimitError, AIInvalidResponseError):
        raise
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        logger.warning("Malformed AI JSON response: %s", exc)
        raise AIInvalidResponseError("AI provider returned malformed structured data.") from exc
    except Exception as exc:
        if "timeout" in str(exc).lower() or "timed out" in str(exc).lower():
            raise AITimeoutError("AI provider request timed out. Please retry.") from exc
        logger.error("Error calling AI provider: %s", exc)
        raise AIInvalidResponseError(f"Failed communicating with AI provider: {exc}") from exc


def get_ai_status(ping: bool = False) -> dict:
    """
    Report whether AGENTIX AI is configured (without exposing API keys).
    When ping=True, validates the configured model and API key with a live minimal check.
    """
    try:
        provider_type, _, model_name = _resolve_provider()
    except AIConfigurationError as exc:
        return {
            "configured": False,
            "verified": False,
            "provider": None,
            "model": None,
            "message": str(exc),
        }

    provider_label = f"{'Gemini' if provider_type == 'gemini' else 'Groq'} ({model_name})"
    if not ping:
        return {
            "configured": True,
            "verified": True,
            "provider": provider_label,
            "model": model_name,
            "message": f"AGENTIX AI active via {provider_label}.",
        }

    try:
        parsed, _ = _call_llm_json(
            "Respond with strict JSON {\"ok\": true}.",
            "Health ping.",
            json_schema={"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]},
        )
        return {
            "configured": True,
            "verified": bool(parsed.get("ok")),
            "provider": provider_label,
            "model": model_name,
            "message": f"Live AI connection verified via {provider_label}.",
        }
    except Exception as exc:
        return {
            "configured": True,
            "verified": False,
            "provider": provider_label,
            "model": model_name,
            "message": f"AI verification failed: {exc}",
        }


def smart_fill_request(prompt: str) -> SmartFillResponse:
    """Parse a student's natural-language prompt via configured LLM and validate with Pydantic."""
    today = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date().isoformat()
    system_prompt = (
        "You are AGENTIX, a digital campus permission assistant. "
        f"Today's date is {today} (Asia/Kolkata). Extract strict JSON matching the schema with exact keys: "
        f"category (one of {VALID_CATEGORIES}), "
        "venue, date (YYYY-MM-DD), start_time (HH:MM 24-hour), end_time (HH:MM 24-hour), "
        "short_reason, detailed_description, required_documents (array of strings). "
        "Never invent approvals."
    )
    parsed, provider = _call_llm_json(system_prompt, prompt, json_schema=SMART_FILL_JSON_SCHEMA)
    try:
        validated = _SmartFillLLMOutput(**parsed)
    except ValidationError as exc:
        raise AIInvalidResponseError(f"AI Smart-Fill output failed schema validation: {exc}") from exc

    category = validated.category if validated.category in VALID_CATEGORIES else "Other"
    return SmartFillResponse(
        category=category,
        venue=validated.venue,
        date=validated.date,
        start_time=validated.start_time,
        end_time=validated.end_time,
        short_reason=validated.short_reason,
        detailed_description=validated.detailed_description,
        required_documents=validated.required_documents or ["Supporting document (PDF/PNG/JPG)"],
        mode="ai_live",
        provider=provider,
        disclaimer="AI-extracted fields. Student must review and confirm before submitting.",
    )


def proof_consistency_check(db: Database, app_id: str) -> ProofConsistencyResponse:
    """
    Extract text from attached documents and invoke real LLM comparison against form fields.
    Minimizes PII sent externally (omits email, phone, and internal credentials).
    """
    req_doc = db.permission_requests.find_one({"app_id": app_id}, {"_id": 0})
    if not req_doc:
        raise ValueError("Permission request not found.")
    student = db.users.find_one({"user_id": req_doc["student_id"]}, {"_id": 0}) or {}
    docs = list(db.uploaded_documents.find({"app_id": app_id}, {"_id": 0}))

    if not docs:
        raise ValueError("No supporting documents attached to this request for consistency analysis.")

    combined_text = "\n".join((d.get("extracted_text") or "") for d in docs).strip()
    ocr_notes = "; ".join(d.get("ocr_note", "") for d in docs if d.get("ocr_note"))
    duplicate_warnings = [d["duplicate_warning"] for d in docs if d.get("duplicate_warning")]

    if not combined_text:
        return ProofConsistencyResponse(
            app_id=app_id,
            summary=(
                "Document is attached, but no selectable PDF text was extracted "
                "(image or scanned PDF where OCR is unavailable). Manual visual review required."
            ),
            review_risk="High" if duplicate_warnings else "Medium",
            risk_label="Review-priority signal only (not a proven fraud probability)",
            matches={"name": None, "date": None, "venue": None, "event": None},
            mismatch_warnings=duplicate_warnings + ["OCR unavailable or scanned PDF has no selectable text."],
            missing_information=["Machine-readable text for automated comparison"],
            suggested_questions=["Inspect the uploaded image/scan visually for student name, date, venue, and official stamp."],
            ocr_status=ocr_notes or "OCR unavailable",
            mode="deterministic_fallback",
            disclaimer="AGENTIX assists human reviewers and never declares a document forged or authentic.",
        )

    system_prompt = (
        "You are AGENTIX, a campus review assistant. Compare the permission form fields against the "
        "extracted document text. Identify discrepancies (such as mismatched dates, venues, or names). "
        "Never claim a document is forged or conclusively fake, and never recommend auto-approval or auto-rejection. "
        "Return strict JSON matching the schema."
    )
    minimal_payload = {
        "student_name": student.get("full_name") or student.get("name"),
        "form": {
            "category": req_doc.get("category"),
            "venue": req_doc.get("venue"),
            "date": req_doc.get("date"),
            "time_slot": req_doc.get("time_slot"),
            "short_reason": req_doc.get("short_reason"),
        },
        "duplicate_file_warnings": duplicate_warnings,
        "extracted_document_text": combined_text[:5000],
    }

    parsed, _ = _call_llm_json(system_prompt, json.dumps(minimal_payload), json_schema=PROOF_JSON_SCHEMA)
    try:
        validated = _ProofLLMOutput(**parsed)
    except ValidationError as exc:
        raise AIInvalidResponseError(f"AI Proof-Consistency response failed validation: {exc}") from exc

    return ProofConsistencyResponse(
        app_id=app_id,
        summary=validated.summary,
        review_risk=validated.review_risk,
        risk_label="Review-priority signal only (not a proven fraud probability)",
        matches=validated.matches,
        mismatch_warnings=list(dict.fromkeys(duplicate_warnings + validated.mismatch_warnings)),
        missing_information=validated.missing_information,
        suggested_questions=validated.suggested_questions,
        ocr_status=ocr_notes or "PDF text extracted via pypdf",
        mode="ai_live",
        disclaimer="Review-priority signal only. Human authority must verify and decide.",
    )


def generate_request_summary(db: Database, app_id: str) -> RequestSummaryResponse:
    """Generate a concise faculty review brief via the configured LLM API."""
    req_doc = db.permission_requests.find_one({"app_id": app_id}, {"_id": 0})
    if not req_doc:
        raise ValueError("Permission request not found.")
    student = db.users.find_one({"user_id": req_doc["student_id"]}, {"_id": 0}) or {}
    elig = evaluate_eligibility(db, req_doc["student_id"])
    docs = list(db.uploaded_documents.find({"app_id": app_id}, {"_id": 0}))

    system_prompt = (
        "You are AGENTIX. Summarize this campus permission request concisely for a faculty reviewer "
        "in JSON {\"summary\": \"...\"}. Include student department, attendance eligibility, venue, date/time, "
        "and document count. Never tell the reviewer to approve or reject."
    )
    payload = {
        "student_name": student.get("full_name") or student.get("name"),
        "department": student.get("department"),
        "attendance_pct": elig["attendance_pct"],
        "meets_75_requirement": elig["eligible"],
        "category": req_doc.get("category"),
        "venue": req_doc.get("venue"),
        "date": req_doc.get("date"),
        "time_slot": req_doc.get("time_slot"),
        "short_reason": req_doc.get("short_reason"),
        "document_count": len(docs),
        "duplicate_warnings": [d.get("duplicate_warning") for d in docs if d.get("duplicate_warning")],
    }
    parsed, _ = _call_llm_json(system_prompt, json.dumps(payload), json_schema=SUMMARY_JSON_SCHEMA)
    try:
        validated = _SummaryLLMOutput(**parsed)
    except ValidationError as exc:
        raise AIInvalidResponseError(f"AI summary output failed validation: {exc}") from exc

    return RequestSummaryResponse(
        app_id=app_id,
        summary=validated.summary,
        attendance_pct=elig["attendance_pct"],
        meets_requirement=elig["eligible"],
        document_count=len(docs),
        mode="ai_live",
    )


def generate_attendance_advice(db: Database, student_id: str) -> AttendanceAdviceResponse:
    """Deterministic mathematical attendance eligibility projection (never modifies records)."""
    elig = evaluate_eligibility(db, student_id)
    pct = elig["attendance_pct"]
    present = elig["present_days"]
    total = elig["total_days"]
    min_req = elig["minimum_required"]
    eligible = elig["eligible"]

    classes_needed = max(0, (3 * total) - (4 * present)) if not eligible else 0
    safe_skip = max(0, ((4 * present) - (3 * total)) // 3) if eligible and total > 0 else 0

    if eligible:
        advice = (
            f"Your attendance is {pct:.2f}% ({present}/{total} classes), meeting the {min_req:.0f}% requirement. "
            f"You are eligible for routine permissions and can miss at most {safe_skip} class(es) "
            "while staying at or above 75%."
        )
    else:
        advice = (
            f"Your attendance is {pct:.2f}% ({present}/{total} classes), below the mandatory {min_req:.0f}% requirement. "
            f"Attending the next {classes_needed} consecutive class(es) without absences will raise your attendance to 75%."
        )

    return AttendanceAdviceResponse(
        student_id=student_id,
        attendance_pct=pct,
        minimum_required=min_req,
        eligible=eligible,
        advice=advice,
        classes_needed_for_75=classes_needed,
        safe_skip_margin=safe_skip,
        mode="deterministic_fallback",
    )
