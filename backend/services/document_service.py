import io
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from pypdf import PdfReader
from pymongo.database import Database

from config import get_settings
from services.crypto_service import append_audit_log, compute_sha256_bytes
from services.notification_service import create_notification

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "document")
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:120] or "document"


def validate_file_magic(ext: str, content: bytes) -> bool:
    """Validate actual file header magic bytes match the declared extension."""
    if ext == ".pdf":
        return content.startswith(b"%PDF-")
    if ext == ".png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in {".jpg", ".jpeg"}:
        return content.startswith(b"\xff\xd8\xff")
    return False


def extract_pdf_text(content: bytes) -> tuple[str, str]:
    """Extract selectable text from PDF bytes using pypdf."""
    try:
        reader = PdfReader(io.BytesIO(content))
        parts: list[str] = []
        for page in reader.pages[:10]:
            txt = page.extract_text() or ""
            if txt.strip():
                parts.append(txt.strip())
        combined = "\n".join(parts).strip()
        if combined:
            return combined[:12000], "PDF text extracted successfully via pypdf."
        return "", "No selectable text found in PDF (scanned PDF — OCR unavailable; human visual review required)."
    except Exception:
        return "", "Could not parse PDF text stream (encrypted or scanned PDF — human visual review required)."


def store_and_verify_document(
    db: Database,
    *,
    app_id: str,
    student_id: str,
    filename: str,
    content_type: str,
    content: bytes,
) -> dict:
    """
    Validate uploaded document, compute SHA-256, detect prior duplicate hashes,
    store safely on disk, extract text when PDF, and record document metadata.
    """
    settings = get_settings()
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()

    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Invalid file type. Allowed formats: PDF, PNG, JPG, JPEG.")

    if not content or len(content) == 0:
        raise ValueError("Uploaded file is empty.")

    if len(content) > settings.MAX_UPLOAD_BYTES:
        raise ValueError(f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")

    if not validate_file_magic(ext, content):
        raise ValueError("File content does not match its declared extension.")

    file_hash = compute_sha256_bytes(content)

    # Check MongoDB for any prior upload with the identical SHA-256 hash
    prior = db.uploaded_documents.find_one(
        {"file_hash": file_hash},
        sort=[("uploaded_at", 1)],
    )
    duplicate_of: Optional[str] = None
    duplicate_warning: Optional[str] = None
    verification_status = "Pending Verification"

    if prior:
        duplicate_of = prior["app_id"]
        duplicate_warning = (
            f"Duplicate attachment detected. This file was previously used in Application #{prior['app_id']}."
        )
        verification_status = "Additional Verification Required"

    if ext == ".pdf":
        extracted_text, ocr_note = extract_pdf_text(content)
    else:
        extracted_text = ""
        ocr_note = "Image file uploaded (OCR unavailable in prototype mode — human visual review required)."

    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    doc_id = f"DOC-{uuid.uuid4().hex[:12].upper()}"
    stored_filename = f"{doc_id}_{safe_name}"
    storage_path = upload_dir / stored_filename
    storage_path.write_bytes(content)

    doc_record = {
        "document_id": doc_id,
        "app_id": app_id,
        "student_id": student_id,
        "filename": safe_name,
        "content_type": content_type or "application/octet-stream",
        "file_size": len(content),
        "file_hash": file_hash,
        "storage_reference": str(stored_filename),
        "extracted_text": extracted_text,
        "ocr_note": ocr_note,
        "duplicate_of": duplicate_of,
        "duplicate_warning": duplicate_warning,
        "verification_status": verification_status,
        "reviewer_notes": "",
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    }
    db.uploaded_documents.insert_one(doc_record)

    # Attach document_id to permission request
    db.permission_requests.update_one(
        {"app_id": app_id},
        {
            "$addToSet": {"document_ids": doc_id},
            "$set": {"updated_at": datetime.now(timezone.utc).isoformat()},
        },
    )

    append_audit_log(
        db,
        app_id=app_id,
        actor_id=student_id,
        action="DOCUMENT_UPLOADED",
        details=f"Document {doc_id} ({safe_name}) SHA256={file_hash[:16]}... duplicate={bool(prior)}",
    )

    if duplicate_warning:
        for role_name in ("faculty", "coordinator", "hod", "admin"):
            create_notification(
                db,
                target_role=role_name,
                app_id=app_id,
                title="Duplicate Document Alert",
                message=f"Application {app_id}: {duplicate_warning}",
                notif_type="warning",
            )

    doc_record.pop("_id", None)
    return doc_record
