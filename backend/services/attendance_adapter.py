import csv
import io
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Optional
from pymongo.database import Database

from config import get_settings
from services.crypto_service import append_audit_log
from services.notification_service import create_notification

SIMULATED_SOURCE_LABEL = "Simulated ERP Data — API-ready integration."


class BaseAttendanceAdapter(ABC):
    """Modular adapter interface for campus attendance sources (ERP API, CSV, Prototype)."""

    @abstractmethod
    def fetch_student_attendance(self, db: Database, student_id: str) -> Optional[dict]:
        raise NotImplementedError


class SimulatedERPAttendanceAdapter(BaseAttendanceAdapter):
    """Prototype adapter backed by MongoDB attendance_records with clear simulated labelling."""

    def fetch_student_attendance(self, db: Database, student_id: str) -> Optional[dict]:
        record = db.attendance_records.find_one({"student_id": student_id}, {"_id": 0})
        if not record:
            return None
        total = int(record.get("total_days", 0))
        present = int(record.get("present_days", 0))
        if total > 0:
            exact_pct = (present / total) * 100.0
            record["exact_attendance_pct"] = exact_pct
            record["attendance_pct"] = round(exact_pct, 2)
        else:
            stored_pct = float(record.get("attendance_pct", 0.0))
            record["exact_attendance_pct"] = stored_pct
            record["attendance_pct"] = round(stored_pct, 2)
        if not record.get("source"):
            record["source"] = SIMULATED_SOURCE_LABEL
        return record


class ExternalERPAttendanceAdapter(BaseAttendanceAdapter):
    """
    Placeholder adapter for authorised college ERP API integration.
    Never scrapes portals or collects student ERP passwords.
    """

    def __init__(self, endpoint_url: str = "", api_token: str = ""):
        self.endpoint_url = endpoint_url
        self.api_token = api_token

    def fetch_student_attendance(self, db: Database, student_id: str) -> Optional[dict]:
        return SimulatedERPAttendanceAdapter().fetch_student_attendance(db, student_id)


def get_attendance_adapter() -> BaseAttendanceAdapter:
    return SimulatedERPAttendanceAdapter()


def build_eligibility_warning(attendance_pct: float, minimum_pct: float = 75.0) -> str:
    pct_display = f"{attendance_pct:.0f}" if float(attendance_pct).is_integer() else f"{attendance_pct:.2f}"
    return (
        f"Your attendance is currently {pct_display}%, which is below the mandatory {minimum_pct:.0f}% requirement. "
        "Routine permissions are blocked to encourage regular class attendance. "
        "Please attend your classes consistently and improve your attendance."
    )


def evaluate_eligibility(db: Database, student_id: str) -> dict:
    """
    Calculate verified attendance percentage on the backend and evaluate the strict 75% gatekeeper.
    Uses `attendance_percentage < 75` (never <= 75 and never rounds up before boundary comparison).
    """
    settings = get_settings()
    policy = db.policies.find_one({"policy_id": "GLOBAL"}, {"_id": 0}) or {}
    min_pct = float(policy.get("min_attendance_pct", settings.ATTENDANCE_MIN_PCT))
    adapter = get_attendance_adapter()
    record = adapter.fetch_student_attendance(db, student_id)

    if not record:
        return {
            "student_id": student_id,
            "attendance_pct": 0.0,
            "present_days": 0,
            "total_days": 0,
            "missed_days": 0,
            "monthly_quota_used": 0,
            "subjects": [],
            "eligible": False,
            "minimum_required": min_pct,
            "source": SIMULATED_SOURCE_LABEL,
            "last_synced_at": datetime.now(timezone.utc).isoformat(),
            "warning": build_eligibility_warning(0.0, min_pct),
        }

    total_days = int(record.get("total_days", 0))
    present_days = int(record.get("present_days", 0))
    exact_pct = (present_days / total_days) * 100.0 if total_days > 0 else float(record.get("attendance_pct", 0.0))
    display_pct = round(exact_pct, 2)
    # Critical rule: strictly `attendance_percentage < 75` is NOT eligible
    eligible = not (exact_pct < min_pct)
    warning = None if eligible else build_eligibility_warning(display_pct, min_pct)

    return {
        "student_id": student_id,
        "attendance_pct": display_pct,
        "present_days": present_days,
        "total_days": total_days,
        "missed_days": max(0, total_days - present_days),
        "monthly_quota_used": int(record.get("monthly_quota_used", 0)),
        "subjects": record.get("subjects", []),
        "eligible": eligible,
        "minimum_required": min_pct,
        "source": record.get("source", SIMULATED_SOURCE_LABEL),
        "last_synced_at": record.get("last_synced_at", datetime.now(timezone.utc).isoformat()),
        "warning": warning,
    }


def upsert_attendance_record(
    db: Database,
    *,
    student_id: str,
    present_days: int,
    total_days: int,
    source: str,
    monthly_quota_used: Optional[int] = None,
) -> dict:
    """Safely calculate percentage and upsert an attendance record."""
    if total_days <= 0 or present_days < 0 or present_days > total_days:
        raise ValueError("Invalid attendance counts: require 0 <= present_days <= total_days and total_days > 0.")

    exact_pct = (present_days / total_days) * 100.0
    pct = round(exact_pct, 2)
    now_iso = datetime.now(timezone.utc).isoformat()
    existing = db.attendance_records.find_one({"student_id": student_id}) or {}
    quota = existing.get("monthly_quota_used", 0) if monthly_quota_used is None else monthly_quota_used
    subjects = existing.get("subjects", [])

    doc = {
        "student_id": student_id,
        "attendance_pct": pct,
        "present_days": present_days,
        "total_days": total_days,
        "monthly_quota_used": quota,
        "subjects": subjects,
        "last_synced_at": now_iso,
        "source": source,
    }
    db.attendance_records.update_one(
        {"student_id": student_id},
        {"$set": doc},
        upsert=True,
    )

    if exact_pct < get_settings().ATTENDANCE_MIN_PCT:
        create_notification(
            db,
            user_id=student_id,
            title="Attendance Eligibility Alert",
            message=build_eligibility_warning(pct, get_settings().ATTENDANCE_MIN_PCT),
            notif_type="warning",
        )
    return doc


def import_attendance_csv(db: Database, csv_bytes: bytes, actor_id: str) -> dict:
    """
    Validate and safely import daily attendance CSV rows.
    Accepted identifier column: student_id, registration_number, or roll_number.
    Required numeric columns: present_days, total_days.
    """
    try:
        text = csv_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("CSV file must be UTF-8 encoded.")

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV file is empty or missing header row.")

    headers = {h.strip().lower() for h in reader.fieldnames if h}
    has_id_col = any(col in headers for col in ("student_id", "registration_number", "roll_number"))
    if not has_id_col or "present_days" not in headers or "total_days" not in headers:
        raise ValueError(
            "CSV must include columns: (student_id or registration_number or roll_number), present_days, total_days."
        )

    seen_students: set[str] = set()
    imported_count = 0
    rejected_rows: list[dict] = []
    updated_students: list[dict] = []
    sync_time = datetime.now(timezone.utc).isoformat()

    for line_num, raw_row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items()}
        identifier = (
            row.get("student_id")
            or row.get("registration_number")
            or row.get("roll_number")
            or ""
        )
        if not identifier:
            rejected_rows.append({"row": line_num, "reason": "Missing student_id / registration_number."})
            continue

        student = db.users.find_one(
            {
                "role": "student",
                "$or": [
                    {"user_id": identifier},
                    {"registration_number": identifier.upper()},
                    {"roll_number": identifier.upper()},
                ],
            }
        )
        if not student:
            rejected_rows.append({"row": line_num, "identifier": identifier, "reason": "Student not found."})
            continue

        sid = student["user_id"]
        if sid in seen_students:
            rejected_rows.append({"row": line_num, "identifier": identifier, "reason": "Duplicate student row in CSV."})
            continue
        seen_students.add(sid)

        try:
            present = int(row.get("present_days", ""))
            total = int(row.get("total_days", ""))
        except ValueError:
            rejected_rows.append({"row": line_num, "identifier": identifier, "reason": "present_days and total_days must be integers."})
            continue

        if total <= 0 or present < 0 or present > total:
            rejected_rows.append(
                {"row": line_num, "identifier": identifier, "reason": "Invalid counts (require 0 <= present_days <= total_days and total_days > 0)."}
            )
            continue

        source = row.get("source") or "Admin CSV Attendance Import (Verified Batch)"
        updated = upsert_attendance_record(
            db,
            student_id=sid,
            present_days=present,
            total_days=total,
            source=source,
        )
        imported_count += 1
        updated_students.append(
            {
                "student_id": sid,
                "name": student.get("full_name") or student.get("name"),
                "registration_number": student.get("registration_number") or student.get("roll_number"),
                "attendance_pct": updated["attendance_pct"],
            }
        )

    append_audit_log(
        db,
        app_id="SYSTEM",
        actor_id=actor_id,
        action="ATTENDANCE_CSV_IMPORT",
        details=f"Imported {imported_count} records, rejected {len(rejected_rows)} rows.",
    )

    return {
        "imported": imported_count,
        "rejected_count": len(rejected_rows),
        "rejected_rows": rejected_rows,
        "updated_students": updated_students,
        "synced_at": sync_time,
        "source": "Admin CSV Attendance Import",
    }
