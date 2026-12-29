from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import uuid

# Ensure backend directory is on sys.path when invoked as `python seed.py`
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from auth import hash_password
from config import get_settings
from database import ensure_indexes, get_db
from services.attendance_adapter import SIMULATED_SOURCE_LABEL
from services.crypto_service import append_audit_log, compute_sha256_bytes
from services.notification_service import create_notification
from services.workflow_engine import _issue_digital_pass, ensure_default_workflows


def build_sample_pdf(text: str) -> bytes:
    """Create a minimal standards-compliant single-page PDF containing selectable text."""
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1", errors="ignore")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode("ascii") + stream + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(out)


def seed_demo_data(reset: bool = True) -> dict:
    """
    Seed development/demo accounts, attendance records, workflows, and sample requests.
    Clearly labelled as development/demo data only — never use these credentials in production.
    """
    settings = get_settings()
    db = get_db()
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)

    if reset:
        for coll in (
            "users",
            "attendance_records",
            "permission_requests",
            "workflows",
            "policies",
            "approval_actions",
            "uploaded_documents",
            "digital_passes",
            "audit_logs",
            "notifications",
            "verification_records",
            "counters",
            "revoked_tokens",
            "password_resets",
            "email_verifications",
            "staff_invitations",
        ):
            db[coll].drop()

    ensure_indexes(db)
    ensure_default_workflows(db, created_by="ADM-2026-001")

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    tomorrow_str = (now + timedelta(days=1)).date().isoformat()
    next_week_str = (now + timedelta(days=4)).date().isoformat()

    demo_users = [
        {
            "user_id": "STU-2026-001",
            "full_name": "Aarav Sharma",
            "name": "Aarav Sharma",
            "email": "aarav.student@campus.edu",
            "registration_number": "CS23B101",
            "roll_number": "CS23B101",
            "employee_id": None,
            "phone_number": "+91-9876543210",
            "designation": None,
            "role": "student",
            "department": "Computer Science & Engineering",
            "year": "3rd Year",
            "semester": "6th Sem",
            "password_hash": hash_password("Student@123"),
            "email_verified": True,
            "account_status": "active",
            "created_at": now_iso,
            "updated_at": now_iso,
            "last_login": None,
        },
        {
            "user_id": "STU-2026-002",
            "full_name": "Rohan Verma",
            "name": "Rohan Verma",
            "email": "rohan.student@campus.edu",
            "registration_number": "CS23B102",
            "roll_number": "CS23B102",
            "employee_id": None,
            "phone_number": "+91-9876543211",
            "designation": None,
            "role": "student",
            "department": "Computer Science & Engineering",
            "year": "3rd Year",
            "semester": "6th Sem",
            "password_hash": hash_password("Student@123"),
            "email_verified": True,
            "account_status": "active",
            "created_at": now_iso,
            "updated_at": now_iso,
            "last_login": None,
        },
        {
            "user_id": "FAC-2026-001",
            "full_name": "Dr. Priya Nair",
            "name": "Dr. Priya Nair",
            "email": "priya.faculty@campus.edu",
            "registration_number": None,
            "roll_number": None,
            "employee_id": "EMP-FAC-101",
            "phone_number": "+91-9876500101",
            "designation": "Associate Professor & Lab Coordinator",
            "role": "faculty",
            "department": "Computer Science & Engineering",
            "year": None,
            "semester": None,
            "password_hash": hash_password("Faculty@123"),
            "email_verified": True,
            "account_status": "active",
            "created_at": now_iso,
            "updated_at": now_iso,
            "last_login": None,
        },
        {
            "user_id": "CRD-2026-001",
            "full_name": "Coach Vikram Menon",
            "name": "Coach Vikram Menon",
            "email": "vikram.coordinator@campus.edu",
            "registration_number": None,
            "roll_number": None,
            "employee_id": "EMP-CRD-102",
            "phone_number": "+91-9876500102",
            "designation": "Sports Coordinator",
            "role": "coordinator",
            "department": "Physical Education",
            "year": None,
            "semester": None,
            "password_hash": hash_password("Faculty@123"),
            "email_verified": True,
            "account_status": "active",
            "created_at": now_iso,
            "updated_at": now_iso,
            "last_login": None,
        },
        {
            "user_id": "HOD-2026-001",
            "full_name": "Prof. Rajesh Kulkarni",
            "name": "Prof. Rajesh Kulkarni",
            "email": "rajesh.hod@campus.edu",
            "registration_number": None,
            "roll_number": None,
            "employee_id": "EMP-HOD-201",
            "phone_number": "+91-9876500201",
            "designation": "Head of Department (CSE)",
            "role": "hod",
            "department": "Computer Science & Engineering",
            "year": None,
            "semester": None,
            "password_hash": hash_password("Hod@123"),
            "email_verified": True,
            "account_status": "active",
            "created_at": now_iso,
            "updated_at": now_iso,
            "last_login": None,
        },
        {
            "user_id": "ADM-2026-001",
            "full_name": "Meera Krishnan",
            "name": "Meera Krishnan",
            "email": "admin@campus.edu",
            "registration_number": None,
            "roll_number": None,
            "employee_id": "EMP-ADM-001",
            "phone_number": "+91-9876500001",
            "designation": "Campus Registrar & Administrator",
            "role": "admin",
            "department": "Campus Administration",
            "year": None,
            "semester": None,
            "password_hash": hash_password("Admin@123"),
            "email_verified": True,
            "account_status": "active",
            "created_at": now_iso,
            "updated_at": now_iso,
            "last_login": None,
        },
        {
            "user_id": "GRD-2026-001",
            "full_name": "Suresh Patil",
            "name": "Suresh Patil",
            "email": "guard@campus.edu",
            "registration_number": None,
            "roll_number": None,
            "employee_id": "EMP-GRD-301",
            "phone_number": "+91-9876500301",
            "designation": "Chief Campus Security & Lab Verifier",
            "role": "guard",
            "department": "Campus Security & Labs",
            "year": None,
            "semester": None,
            "password_hash": hash_password("Guard@123"),
            "email_verified": True,
            "account_status": "active",
            "created_at": now_iso,
            "updated_at": now_iso,
            "last_login": None,
        },
    ]
    db.users.insert_many(demo_users)

    # Attendance records: Student A (88% - Eligible) & Student B (68% - Blocked)
    attendance_docs = [
        {
            "student_id": "STU-2026-001",
            "attendance_pct": 88.0,
            "present_days": 88,
            "total_days": 100,
            "monthly_quota_used": 2,
            "subjects": [
                {"subject_code": "CS601", "subject_name": "Artificial Intelligence", "attended": 22, "total": 24, "percentage": 91.67},
                {"subject_code": "CS602", "subject_name": "Database Management Systems", "attended": 18, "total": 20, "percentage": 90.0},
                {"subject_code": "CS603", "subject_name": "Software Engineering", "attended": 17, "total": 20, "percentage": 85.0},
                {"subject_code": "CS604", "subject_name": "Computer Networks", "attended": 16, "total": 18, "percentage": 88.89},
                {"subject_code": "CS605", "subject_name": "Cloud Architecture", "attended": 15, "total": 18, "percentage": 83.33},
            ],
            "last_synced_at": now_iso,
            "source": SIMULATED_SOURCE_LABEL,
        },
        {
            "student_id": "STU-2026-002",
            "attendance_pct": 68.0,
            "present_days": 68,
            "total_days": 100,
            "monthly_quota_used": 0,
            "subjects": [
                {"subject_code": "CS601", "subject_name": "Artificial Intelligence", "attended": 15, "total": 24, "percentage": 62.5},
                {"subject_code": "CS602", "subject_name": "Database Management Systems", "attended": 14, "total": 20, "percentage": 70.0},
                {"subject_code": "CS603", "subject_name": "Software Engineering", "attended": 13, "total": 20, "percentage": 65.0},
                {"subject_code": "CS604", "subject_name": "Computer Networks", "attended": 13, "total": 18, "percentage": 72.22},
                {"subject_code": "CS605", "subject_name": "Cloud Architecture", "attended": 13, "total": 18, "percentage": 72.22},
            ],
            "last_synced_at": now_iso,
            "source": SIMULATED_SOURCE_LABEL,
        },
    ]
    db.attendance_records.insert_many(attendance_docs)

    def create_seed_doc(app_id: str, filename: str, text_content: str, status_val: str = "Verified by Reviewer") -> str:
        pdf_bytes = build_sample_pdf(text_content)
        doc_id = f"DOC-{uuid.uuid4().hex[:10].upper()}"
        stored_name = f"{doc_id}_{filename}"
        (upload_dir / stored_name).write_bytes(pdf_bytes)
        file_hash = compute_sha256_bytes(pdf_bytes)
        db.uploaded_documents.insert_one(
            {
                "document_id": doc_id,
                "app_id": app_id,
                "student_id": "STU-2026-001",
                "filename": filename,
                "content_type": "application/pdf",
                "file_size": len(pdf_bytes),
                "file_hash": file_hash,
                "storage_reference": stored_name,
                "extracted_text": text_content,
                "ocr_note": "PDF text extracted successfully via pypdf.",
                "duplicate_of": None,
                "duplicate_warning": None,
                "verification_status": status_val,
                "reviewer_notes": "Verified mentor signature." if status_val == "Verified by Reviewer" else "",
                "uploaded_at": now_iso,
            }
        )
        return doc_id

    # Sample 1: APPROVED_LOCKED Lab Access with active rotating 6-digit TOTP pass
    doc1 = create_seed_doc(
        "PT-2026-0001",
        "sagara_lab_approval_letter.pdf",
        f"Student: Aarav Sharma CS23B101 | Venue: Sagara AI Lab | Date: {tomorrow_str} | Hackathon prototype testing.",
        "Verified by Reviewer",
    )
    req1 = {
        "app_id": "PT-2026-0001",
        "student_id": "STU-2026-001",
        "category": "Lab Access",
        "venue": "Sagara AI Lab",
        "date": tomorrow_str,
        "start_time": "14:00",
        "end_time": "17:00",
        "time_slot": "14:00 - 17:00",
        "short_reason": "AGENTIX 2K26 Hackathon Team Prototype Lab Testing",
        "detailed_description": "Requesting extended access to Sagara AI Lab GPU workstations for final hackathon model evaluation.",
        "additional_info": "Faculty mentor Dr. Priya Nair supervising remotely.",
        "document_ids": [doc1],
        "workflow_id": "WF-LAB",
        "workflow_stages": [
            {
                "index": 0,
                "stage_name": "Coordinator Review",
                "role": "faculty",
                "status": "APPROVED",
                "actor_name": "Dr. Priya Nair",
                "timestamp": (now - timedelta(hours=4)).isoformat(),
                "comments": "Verified lab slot availability and team roster.",
            },
            {
                "index": 1,
                "stage_name": "HOD Approval",
                "role": "hod",
                "status": "APPROVED",
                "actor_name": "Prof. Rajesh Kulkarni",
                "timestamp": (now - timedelta(hours=2)).isoformat(),
                "comments": "Approved. Follow lab safety guidelines.",
            },
        ],
        "current_stage_index": 1,
        "current_stage": "Final Approval Complete",
        "assigned_role": None,
        "status": "APPROVED",
        "locked": True,
        "created_at": (now - timedelta(hours=6)).isoformat(),
        "updated_at": (now - timedelta(hours=2)).isoformat(),
    }
    db.permission_requests.insert_one(req1)
    db.approval_actions.insert_many(
        [
            {
                "action_id": "ACT-SEED-001",
                "app_id": "PT-2026-0001",
                "actor_id": "FAC-2026-001",
                "actor_name": "Dr. Priya Nair",
                "actor_role": "faculty",
                "action": "APPROVE",
                "comments": "Verified lab slot availability and team roster.",
                "stage": "Coordinator Review",
                "timestamp": (now - timedelta(hours=4)).isoformat(),
            },
            {
                "action_id": "ACT-SEED-002",
                "app_id": "PT-2026-0001",
                "actor_id": "HOD-2026-001",
                "actor_name": "Prof. Rajesh Kulkarni",
                "actor_role": "hod",
                "action": "APPROVE",
                "comments": "Approved. Follow lab safety guidelines.",
                "stage": "HOD Approval",
                "timestamp": (now - timedelta(hours=2)).isoformat(),
            },
        ]
    )
    append_audit_log(db, app_id="PT-2026-0001", actor_id="STU-2026-001", action="APPLICATION_SUBMITTED", details="Lab Access Sagara AI Lab")
    append_audit_log(db, app_id="PT-2026-0001", actor_id="STU-2026-001", action="DOCUMENT_UPLOADED", details=f"Document {doc1}")
    append_audit_log(db, app_id="PT-2026-0001", actor_id="FAC-2026-001", action="STAGE_APPROVE", details="Coordinator Review cleared")
    append_audit_log(db, app_id="PT-2026-0001", actor_id="HOD-2026-001", action="APPLICATION_APPROVED_LOCKED", details="Final approval complete")
    _issue_digital_pass(db, req1, one_time_use=True)

    # Sample 2: UNDER_REVIEW at HOD stage
    doc2 = create_seed_doc(
        "PT-2026-0002",
        "agentix_hackathon_invite.pdf",
        f"Official Invitation: Aarav Sharma invited to AGENTIX 2K26 Hackathon at Main Auditorium on {next_week_str}.",
        "Pending Verification",
    )
    req2 = {
        "app_id": "PT-2026-0002",
        "student_id": "STU-2026-001",
        "category": "Events and Hackathons",
        "venue": "Main Auditorium",
        "date": next_week_str,
        "start_time": "09:00",
        "end_time": "18:00",
        "time_slot": "09:00 - 18:00",
        "short_reason": "National AI & Cloud Hackathon Finals",
        "detailed_description": "Representing CSE Department in the AGENTIX 2K26 Grand Finale at Main Auditorium.",
        "additional_info": "Team ID: AGX-42",
        "document_ids": [doc2],
        "workflow_id": "WF-EVENTS",
        "workflow_stages": [
            {
                "index": 0,
                "stage_name": "Coordinator Review",
                "role": "faculty",
                "status": "APPROVED",
                "actor_name": "Dr. Priya Nair",
                "timestamp": (now - timedelta(hours=1)).isoformat(),
                "comments": "Team registration confirmed.",
            },
            {
                "index": 1,
                "stage_name": "HOD Review",
                "role": "hod",
                "status": "PENDING",
                "actor_name": None,
                "timestamp": None,
                "comments": "",
            },
            {
                "index": 2,
                "stage_name": "Admin Final Approval",
                "role": "admin",
                "status": "PENDING",
                "actor_name": None,
                "timestamp": None,
                "comments": "",
            },
        ],
        "current_stage_index": 1,
        "current_stage": "HOD Review",
        "assigned_role": "hod",
        "status": "UNDER_REVIEW",
        "locked": False,
        "created_at": (now - timedelta(hours=3)).isoformat(),
        "updated_at": (now - timedelta(hours=1)).isoformat(),
    }
    db.permission_requests.insert_one(req2)
    db.approval_actions.insert_one(
        {
            "action_id": "ACT-SEED-003",
            "app_id": "PT-2026-0002",
            "actor_id": "FAC-2026-001",
            "actor_name": "Dr. Priya Nair",
            "actor_role": "faculty",
            "action": "FORWARD",
            "comments": "Team registration confirmed.",
            "stage": "Coordinator Review",
            "timestamp": (now - timedelta(hours=1)).isoformat(),
        }
    )
    append_audit_log(db, app_id="PT-2026-0002", actor_id="STU-2026-001", action="APPLICATION_SUBMITTED", details="Events and Hackathons")
    append_audit_log(db, app_id="PT-2026-0002", actor_id="FAC-2026-001", action="STAGE_FORWARD", details="Forwarded to HOD Review")

    # Sample 3: SUBMITTED waiting at Faculty/Coordinator stage
    doc3 = create_seed_doc(
        "PT-2026-0003",
        "iot_sensor_requisition.pdf",
        f"Equipment Requisition: Aarav Sharma requests Edge AI Camera Kit for Robotics Lab on {next_week_str}.",
        "Pending Verification",
    )
    req3 = {
        "app_id": "PT-2026-0003",
        "student_id": "STU-2026-001",
        "category": "Equipment Requests",
        "venue": "Robotics & IoT Lab",
        "date": next_week_str,
        "start_time": "11:00",
        "end_time": "15:00",
        "time_slot": "11:00 - 15:00",
        "short_reason": "Edge AI Camera Kit Checkout",
        "detailed_description": "Borrowing Jetson Nano & optical sensor kit for capstone prototype demo.",
        "additional_info": "",
        "document_ids": [doc3],
        "workflow_id": "WF-EQUIPMENT",
        "workflow_stages": [
            {"index": 0, "stage_name": "Coordinator Review", "role": "faculty", "status": "PENDING", "actor_name": None, "timestamp": None, "comments": ""},
            {"index": 1, "stage_name": "HOD Approval", "role": "hod", "status": "PENDING", "actor_name": None, "timestamp": None, "comments": ""},
        ],
        "current_stage_index": 0,
        "current_stage": "Coordinator Review",
        "assigned_role": "faculty",
        "status": "SUBMITTED",
        "locked": False,
        "created_at": (now - timedelta(minutes=45)).isoformat(),
        "updated_at": (now - timedelta(minutes=45)).isoformat(),
    }
    db.permission_requests.insert_one(req3)
    append_audit_log(db, app_id="PT-2026-0003", actor_id="STU-2026-001", action="APPLICATION_SUBMITTED", details="Equipment Requests")

    # Set atomic counter past seeded IDs
    year = now.year
    db.counters.update_one({"_id": f"app_id_{year}"}, {"$set": {"seq": 3}}, upsert=True)

    # Initial notifications
    create_notification(
        db,
        user_id="STU-2026-002",
        title="Attendance Eligibility Warning",
        message="Your attendance is currently 68%, which is below the mandatory 75% requirement. Routine permissions are blocked.",
        notif_type="warning",
    )
    create_notification(
        db,
        target_role="faculty",
        app_id="PT-2026-0003",
        title="New Application Awaiting Review",
        message="PT-2026-0003 (Equipment Requests) from Aarav Sharma awaits Coordinator Review.",
        notif_type="info",
    )
    create_notification(
        db,
        target_role="hod",
        app_id="PT-2026-0002",
        title="Application Forwarded to HOD",
        message="PT-2026-0002 (Events and Hackathons) awaits HOD Review.",
        notif_type="info",
    )

    return {
        "users_created": len(demo_users),
        "requests_seeded": 3,
        "note": "Demo accounts seeded for development/hackathon demonstration only.",
    }


if __name__ == "__main__":
    summary = seed_demo_data(reset=True)
    print("Seed completed:", summary)
