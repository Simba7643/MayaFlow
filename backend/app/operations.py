"""Transactional side-effect creation with database-enforced idempotency.

INSERT ON CONFLICT protects the business transaction from duplicate delivery
requests. Helpers do not commit or send email; the worker handles delivery.
"""

from hashlib import sha256
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import User, Membership, uuidstr
from .models_operations import Notification, NotificationPreference, OutboxJob, PushSubscription


def once(db: Session, model, key_name: str, key: str, values: dict):
    """Return (record, inserted), including records not flushed by the caller yet."""
    for pending in db.new:
        if isinstance(pending, model) and getattr(pending, key_name, None) == key:
            return pending, False
    existing = db.scalar(select(model).where(getattr(model, key_name) == key))
    if existing:
        return existing, False
    identifier = uuidstr()
    payload = {**values, "id": identifier, key_name: key}
    dialect = db.bind.dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        raise RuntimeError("Transactional idempotency requires PostgreSQL or development SQLite")
    result = db.execute(
        insert(model).values(**payload).on_conflict_do_nothing(index_elements=[key_name])
    )
    if result.rowcount:
        return db.get(model, identifier), True
    return db.scalar(select(model).where(getattr(model, key_name) == key)), False


def queue_email(
    db: Session,
    to: str,
    subject: str,
    body: str,
    idempotency_key: str,
    organization_id: str | None = None,
    notification_user_id: str | None = None,
    notification_category: str = "",
):
    key = "mail:" + sha256(idempotency_key.encode()).hexdigest()
    payload = {"to": to, "subject": " ".join(subject.splitlines())[:200], "body": body}
    if notification_user_id:
        payload.update(
            {
                "notification_user_id": notification_user_id,
                "notification_category": notification_category,
            }
        )
    job, _ = once(
        db,
        OutboxJob,
        "idempotency_key",
        key,
        {"kind": "email", "organization_id": organization_id, "payload": payload},
    )
    return job


def notify(
    db: Session,
    organization_id: str,
    user_id: str,
    title: str,
    body: str = "",
    link: str = "/workspace/notifications",
    event_key: str = "",
):
    if not event_key:
        raise ValueError("A stable event key is required to prevent duplicate notifications")
    # A stale task assignment must not deliver business data to a removed recipient.
    member = db.scalar(
        select(Membership.id).where(
            Membership.organization_id == organization_id,
            Membership.user_id == user_id,
            Membership.is_active.is_(True),
        )
    )
    user = db.get(User, user_id)
    if not member or not user or not user.is_active:
        return None
    key = f"{organization_id}:{user_id}:" + sha256(event_key.encode()).hexdigest()
    category = event_key.split(":", 1)[0]
    pref = db.scalar(
        select(NotificationPreference).where(
            NotificationPreference.organization_id == organization_id,
            NotificationPreference.user_id == user_id,
        )
    )
    if pref and pref.categories.get(category) is False:
        return None
    safe_link = (
        link
        if link.startswith("/") and not link.startswith("//") and "\\" not in link
        else "/workspace/notifications"
    )
    notification, inserted = once(
        db,
        Notification,
        "event_key",
        key,
        {
            "organization_id": organization_id,
            "user_id": user_id,
            "title": title[:200],
            "body": body[:5000],
            "link": safe_link,
        },
    )
    if not inserted:
        return notification
    if user.email_verified and (pref is None or pref.email_enabled):
        from .config import settings

        queue_email(
            db,
            user.email,
            title,
            body + "\n\n" + settings.public_url.rstrip("/") + safe_link,
            idempotency_key=key,
            organization_id=organization_id,
            notification_user_id=user_id,
            notification_category=category,
        )
    if pref and pref.browser_enabled:
        for sub in db.scalars(
            select(PushSubscription).where(
                PushSubscription.organization_id == organization_id,
                PushSubscription.user_id == user_id,
            )
        ).all():
            once(
                db,
                OutboxJob,
                "idempotency_key",
                "push:" + sha256((key + sub.id).encode()).hexdigest(),
                {
                    "kind": "push",
                    "organization_id": organization_id,
                    "payload": {
                        "subscription_id": sub.id,
                        "title": title[:200],
                        "body": body[:500],
                        "url": safe_link,
                        "notification_category": category,
                    },
                },
            )
    return notification
