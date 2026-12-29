import logging
from typing import Optional
from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database

from config import get_settings

logger = logging.getLogger("permission_track.database")

_client: Optional[MongoClient] = None
_db_override: Optional[Database] = None


def get_client() -> MongoClient:
    """Return a singleton MongoClient configured from settings."""
    global _client
    if _client is None:
        settings = get_settings()
        _client = MongoClient(settings.MONGODB_URI, serverSelectionTimeoutMS=5000)
    return _client


def set_db_override(db: Optional[Database]) -> None:
    """Override the active database instance (used by automated tests)."""
    global _db_override
    _db_override = db


def get_db() -> Database:
    """Return the active MongoDB database instance."""
    if _db_override is not None:
        return _db_override
    settings = get_settings()
    return get_client()[settings.MONGODB_DB_NAME]


def ensure_indexes(db: Optional[Database] = None) -> None:
    """Create indexes and unique constraints across all Permission Track collections."""
    target = db if db is not None else get_db()

    # users
    target.users.create_index([("user_id", ASCENDING)], unique=True)
    target.users.create_index([("email", ASCENDING)], unique=True)
    target.users.create_index(
        [("registration_number", ASCENDING)],
        unique=True,
        partialFilterExpression={"registration_number": {"$type": "string"}},
    )
    target.users.create_index(
        [("roll_number", ASCENDING)],
        unique=True,
        partialFilterExpression={"roll_number": {"$type": "string"}},
    )
    target.users.create_index(
        [("employee_id", ASCENDING)],
        unique=True,
        partialFilterExpression={"employee_id": {"$type": "string"}},
    )
    target.users.create_index([("role", ASCENDING)])

    # attendance_records
    target.attendance_records.create_index([("student_id", ASCENDING)], unique=True)

    # permission_requests
    target.permission_requests.create_index([("app_id", ASCENDING)], unique=True)
    target.permission_requests.create_index([("student_id", ASCENDING), ("created_at", DESCENDING)])
    target.permission_requests.create_index([("status", ASCENDING)])
    target.permission_requests.create_index([("assigned_role", ASCENDING), ("status", ASCENDING)])
    target.permission_requests.create_index([("category", ASCENDING)])

    # workflows
    target.workflows.create_index([("workflow_id", ASCENDING)], unique=True)
    target.workflows.create_index([("category", ASCENDING)], unique=True)

    # policies
    target.policies.create_index([("policy_id", ASCENDING)], unique=True)

    # approval_actions
    target.approval_actions.create_index([("action_id", ASCENDING)], unique=True)
    target.approval_actions.create_index([("app_id", ASCENDING), ("timestamp", ASCENDING)])

    # uploaded_documents
    target.uploaded_documents.create_index([("document_id", ASCENDING)], unique=True)
    target.uploaded_documents.create_index([("file_hash", ASCENDING)])
    target.uploaded_documents.create_index([("app_id", ASCENDING)])

    # digital_passes
    target.digital_passes.create_index([("pass_id", ASCENDING)], unique=True)
    target.digital_passes.create_index([("app_id", ASCENDING)], unique=True)

    # audit_logs
    target.audit_logs.create_index([("log_id", ASCENDING)], unique=True)
    target.audit_logs.create_index([("app_id", ASCENDING), ("sequence", ASCENDING)])

    # notifications
    target.notifications.create_index([("notification_id", ASCENDING)], unique=True)
    target.notifications.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    target.notifications.create_index([("target_role", ASCENDING), ("created_at", DESCENDING)])

    # verification_records
    target.verification_records.create_index([("verification_id", ASCENDING)], unique=True)
    target.verification_records.create_index([("app_id", ASCENDING), ("timestamp", DESCENDING)])

    # security tokens & invitations
    target.revoked_tokens.create_index([("jti", ASCENDING)], unique=True)
    target.revoked_tokens.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)
    target.password_resets.create_index([("token_hash", ASCENDING)], unique=True)
    target.password_resets.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)
    target.email_verifications.create_index([("token_hash", ASCENDING)], unique=True)
    target.email_verifications.create_index([("user_id", ASCENDING), ("used", ASCENDING)])
    target.email_verifications.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)
    target.staff_invitations.create_index([("invitation_id", ASCENDING)], unique=True)
    target.staff_invitations.create_index([("code_hash", ASCENDING)], unique=True)
    target.staff_invitations.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)

    logger.debug("MongoDB indexes ensured.")
