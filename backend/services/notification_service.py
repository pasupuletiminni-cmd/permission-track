from datetime import datetime, timezone
import logging
from typing import Optional
import uuid
from pymongo.database import Database

from services.email_service import send_email

logger = logging.getLogger("permission_track.notifications")


def create_notification(
    db: Database,
    *,
    title: str,
    message: str,
    notif_type: str = "info",
    app_id: Optional[str] = None,
    user_id: Optional[str] = None,
    target_role: Optional[str] = None,
) -> dict:
    """Create and persist an in-app notification for a specific user or role."""
    doc = {
        "notification_id": f"NTF-{uuid.uuid4().hex[:12].upper()}",
        "user_id": user_id,
        "target_role": target_role,
        "app_id": app_id,
        "title": title,
        "message": message,
        "type": notif_type,
        "read": False,
        "read_by": [],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    db.notifications.insert_one(doc)
    doc.pop("_id", None)
    return doc


def get_user_notifications(db: Database, user: dict, limit: int = 50) -> dict:
    """Fetch notifications addressed to the user directly or their role."""
    uid = user["user_id"]
    role = user["role"]
    query = {"$or": [{"user_id": uid}, {"target_role": role}]}
    items = list(db.notifications.find(query, {"_id": 0}).sort("created_at", -1).limit(limit))
    unread_count = 0
    for item in items:
        is_read = bool(item.get("read")) or uid in item.get("read_by", [])
        item["is_read"] = is_read
        if not is_read:
            unread_count += 1
    return {"notifications": items, "unread_count": unread_count}


def mark_notification_read(db: Database, notification_id: str, user: dict) -> bool:
    """Mark a single notification as read by the current user."""
    uid = user["user_id"]
    role = user["role"]
    notif = db.notifications.find_one(
        {
            "notification_id": notification_id,
            "$or": [{"user_id": uid}, {"target_role": role}],
        }
    )
    if not notif:
        return False
    update: dict = {"$addToSet": {"read_by": uid}}
    if notif.get("user_id") == uid:
        update["$set"] = {"read": True}
    db.notifications.update_one({"notification_id": notification_id}, update)
    return True


def mark_all_notifications_read(db: Database, user: dict) -> int:
    """Mark all visible notifications for the user as read."""
    uid = user["user_id"]
    role = user["role"]
    res1 = db.notifications.update_many(
        {"user_id": uid, "read": False},
        {"$set": {"read": True}, "$addToSet": {"read_by": uid}},
    )
    res2 = db.notifications.update_many(
        {"target_role": role},
        {"$addToSet": {"read_by": uid}},
    )
    return res1.modified_count + res2.modified_count


def send_email_with_status(
    to_email: str,
    subject: str,
    body_text: str,
    html_body: Optional[str] = None,
) -> dict:
    """Send a transactional email via configured SMTP, Resend, or Brevo provider."""
    return send_email(to_email, subject, body_text, html_body=html_body)


def send_transactional_email(
    to_email: str,
    subject: str,
    body_text: str,
    html_body: Optional[str] = None,
) -> bool:
    """Boolean compatibility wrapper around send_email_with_status."""
    return bool(send_email_with_status(to_email, subject, body_text, html_body=html_body)["sent"])
