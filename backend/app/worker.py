"""Durable outbox delivery and scheduled reminders.

Run `python -m app.worker`; use `--once` for a single drain in local development.
PostgreSQL SKIP LOCKED permits several workers. Delivery is at-least-once; stable
email Message-ID and database event keys minimize duplicates after a crash.
"""
import urllib.request
import urllib.error
import argparse
from datetime import date, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from email.message import EmailMessage
import json
import logging
import os
from pathlib import Path
import signal
import time
from sqlalchemy import select, text, or_
from sqlalchemy.exc import IntegrityError
from .config import settings
from .database import SessionLocal
from .models import Organization, Membership, Task, User, utcnow, aware
from .models_operations import (
    OutboxJob,
    PushSubscription,
    AutomationRule,
    AIUsage,
    NotificationPreference,
)
from .operations import notify

log = logging.getLogger("mayaflow.worker")
STOP = False


def tenant_scope(db, organization_id):
    db.info["organization_id"] = organization_id
    if db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.organization_id', :org, true)"), {"org": organization_id}
        )


def claim_job():
    with SessionLocal() as db:
        now = utcnow()
        row = db.scalar(
            select(OutboxJob)
            .where(
                OutboxJob.completed_at.is_(None),
                OutboxJob.attempts < 8,
                OutboxJob.available_at <= now,
                or_(
                    OutboxJob.locked_at.is_(None), OutboxJob.locked_at < now - timedelta(minutes=5)
                ),
            )
            .order_by(OutboxJob.available_at)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if not row:
            return None
        row.locked_at = now
        row.attempts += 1
        result = {
            "id": row.id,
            "kind": row.kind,
            "payload": dict(row.payload),
            "attempts": row.attempts,
            "organization_id": row.organization_id,
            "claim_at": now,
        }
        db.commit()
        return result


def deliver_email(job):
    data = job["payload"]
    if data.get("notification_user_id"):
        with SessionLocal() as db:
            tenant_scope(db, job["organization_id"])
            user = db.get(User, data["notification_user_id"])
            org = db.get(Organization, job["organization_id"])
            member = db.scalar(
                select(Membership.id).where(
                    Membership.organization_id == job["organization_id"],
                    Membership.user_id == data["notification_user_id"],
                    Membership.is_active.is_(True),
                )
            )
            pref = db.scalar(
                select(NotificationPreference).where(
                    NotificationPreference.organization_id == job["organization_id"],
                    NotificationPreference.user_id == data["notification_user_id"],
                )
            )
            if (
                not user
                or not user.is_active
                or not user.email_verified
                or not org
                or not org.is_active
                or not member
                or user.email != data["to"]
                or (
                    pref
                    and (
                        not pref.email_enabled
                        or pref.categories.get(data.get("notification_category", "")) is False
                    )
                )
            ):
                return  # Revocation/opt-out is honored even after the notification was queued.
   
    message = EmailMessage()
    message["From"] = settings.resend_from
    message["To"] = data["to"]
    message["Subject"] = data["subject"]
    message["Message-ID"] = f"<mayaflow-{job['id']}@notifications.local>"
    message.set_content(data["body"])

    if not settings.resend_api_key:
        if settings.production:
            raise RuntimeError("Resend API key is required in production")

        outbox = Path(settings.dev_outbox_dir)
        outbox.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = outbox / (job["id"] + ".eml")

        with os.fdopen(
            os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600),
            "w"
        ) as file:
            file.write(message.as_string())
        return

    payload = {
        "from": settings.resend_from,
        "to": [data["to"]],
        "subject": data["subject"],
        "text": data["body"],
    }

    request = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {settings.resend_api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            response.read()
    except urllib.error.HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Resend email delivery failed (HTTP {exc.code}): {error_body}"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            f"Could not connect to Resend: {exc.reason}"
        ) from exc



def deliver_push(job):
    from pywebpush import webpush, WebPushException

    with SessionLocal() as db:
        tenant_scope(db, job["organization_id"])
        sub = db.get(PushSubscription, job["payload"]["subscription_id"])
        if sub is None or sub.organization_id != job["organization_id"]:
            return
        user = db.get(User, sub.user_id)
        org = db.get(Organization, sub.organization_id)
        member = db.scalar(
            select(Membership.id).where(
                Membership.organization_id == sub.organization_id,
                Membership.user_id == sub.user_id,
                Membership.is_active.is_(True),
            )
        )
        pref = db.scalar(
            select(NotificationPreference).where(
                NotificationPreference.organization_id == sub.organization_id,
                NotificationPreference.user_id == sub.user_id,
            )
        )
        if (
            not user
            or not user.is_active
            or not org
            or not org.is_active
            or not member
            or not pref
            or not pref.browser_enabled
            or pref.categories.get(job["payload"].get("notification_category", "")) is False
        ):
            return
        try:
            webpush(
                subscription_info={"endpoint": sub.endpoint, "keys": sub.keys},
                data=json.dumps({k: job["payload"][k] for k in ("title", "body", "url")}),
                vapid_private_key=settings.vapid_private_key,
                vapid_claims={"sub": settings.vapid_subject},
                ttl=3600,
                timeout=20,
            )
        except WebPushException as exc:
            if exc.response is not None and exc.response.status_code in {404, 410}:
                db.delete(sub)
                db.commit()
                return
            raise


def process_one():
    job = claim_job()
    if job is None:
        return False
    error = None
    try:
        if job["kind"] == "email":
            deliver_email(job)
        elif job["kind"] == "push":
            deliver_push(job)
        else:
            raise RuntimeError("Unsupported job kind")
    except Exception as exc:
        # Do not log payloads, reset tokens, recipient addresses, SMTP responses or keys.
        error = type(exc).__name__
        log.warning(
            "delivery_failed job_id=%s kind=%s attempt=%s error_class=%s",
            job["id"],
            job["kind"],
            job["attempts"],
            error,
        )
    with SessionLocal() as db:
        row = db.get(OutboxJob, job["id"])
        if not row or aware(row.locked_at) != job["claim_at"]:
            return True
        row.locked_at = None
        if error is None:
            row.completed_at = utcnow()
            row.payload = {}  # Delete secrets once delivered; retained status supports diagnostics.
            row.last_error = None
        else:
            row.last_error = error
            row.available_at = utcnow() + timedelta(
                seconds=min(3600, 30 * (2 ** min(row.attempts, 7)))
            )
        db.commit()
    return True


def schedule_reminders():
    """Deduplicated daily reminders; queries are scoped separately for each tenant."""
    lock = None
    if settings.redis_url:
        import redis

        try:
            client = redis.Redis.from_url(
                settings.redis_url, socket_connect_timeout=2, socket_timeout=2
            )
            lock = client.lock("mayaflow:scheduler", timeout=120, blocking=False)
            if not lock.acquire(blocking=False):
                return
        except redis.RedisError:
            log.warning("scheduler_lock_unavailable")
            return
    try:
        with SessionLocal() as index_db:
            org_ids = index_db.scalars(
                select(Organization.id).where(Organization.is_active.is_(True))
            ).all()
        for org_id in org_ids:
            with SessionLocal() as db:
                tenant_scope(db, org_id)
                org = db.get(Organization, org_id)
                rules = db.scalars(
                    select(AutomationRule).where(
                        AutomationRule.organization_id == org_id,
                        AutomationRule.archived_at.is_(None),
                    )
                ).all()
                enabled = {
                    trigger: any(rule.is_enabled for rule in rules if rule.trigger == trigger)
                    if any(rule.trigger == trigger for rule in rules)
                    else True
                    for trigger in ("task_due", "task_overdue")
                }
                try:
                    timezone = ZoneInfo(org.timezone)
                except ZoneInfoNotFoundError:
                    timezone = ZoneInfo("UTC")
                today = utcnow().astimezone(timezone).date()
                tasks = db.scalars(
                    select(Task).where(
                        Task.organization_id == org_id,
                        Task.archived_at.is_(None),
                        Task.status != "done",
                        Task.assignee_id.is_not(None),
                        Task.due_date <= today + timedelta(days=1),
                    )
                ).all()
                for task in tasks:
                    active = db.scalar(
                        select(Membership.id).where(
                            Membership.organization_id == org_id,
                            Membership.user_id == task.assignee_id,
                            Membership.is_active.is_(True),
                            Membership.role.notin_(["customer", "agent"]),
                        )
                    )
                    if not active:
                        continue
                    trigger = "task_overdue" if task.due_date < today else "task_due"
                    if not enabled[trigger]:
                        continue
                    notify(
                        db,
                        org_id,
                        task.assignee_id,
                        "Task overdue"
                        if trigger == "task_overdue"
                        else "A task deadline is approaching",
                        task.title + " · Due " + task.due_date.isoformat(),
                        "/workspace/tasks",
                        event_key=f"{trigger}:{task.id}:{today.isoformat()}",
                    )
                if org.subscription_status == "trialing" and org.trial_ends_at:
                    days = (aware(org.trial_ends_at).astimezone(timezone).date() - today).days
                    if days in {7, 3, 1, 0}:
                        owners = db.scalars(
                            select(Membership.user_id).where(
                                Membership.organization_id == org_id,
                                Membership.role == "owner",
                                Membership.is_active.is_(True),
                            )
                        ).all()
                        for user_id in owners:
                            title = (
                                "Your trial expires today"
                                if days == 0
                                else f"Your trial expires in {days} days"
                            )
                            notify(
                                db,
                                org_id,
                                user_id,
                                title,
                                "Choose a plan to continue editing. Your existing records will be preserved after the trial.",
                                "/workspace/billing",
                                event_key=f"trial:{org.id}:{aware(org.trial_ends_at).date()}:{days}",
                            )
                for usage in db.scalars(
                    select(AIUsage).where(
                        AIUsage.organization_id == org_id,
                        AIUsage.status == "pending",
                        AIUsage.created_at < utcnow() - timedelta(minutes=5),
                    )
                ):
                    usage.status, usage.error_code = "failed", "request_interrupted"
                try:
                    db.commit()
                except IntegrityError:
                    db.rollback()  # Concurrent scheduler already created a uniquely keyed event.
    finally:
        if lock:
            try:
                lock.release()
            except Exception:
                log.warning("scheduler_lock_expired")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--once",
        action="store_true",
        help="Schedule and drain currently available jobs, then exit.",
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )

    def stop(*_):
        global STOP
        STOP = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    last_scheduled = 0.0
    while not STOP:
        try:
            if time.monotonic() - last_scheduled > 60:
                schedule_reminders()
                last_scheduled = time.monotonic()
            processed = process_one()
            if args.once and not processed:
                return
            if not processed:
                time.sleep(2)
        except Exception as exc:
            log.error("worker_iteration_failed error_class=%s", type(exc).__name__)
            if args.once:
                raise
            time.sleep(5)


if __name__ == "__main__":
    main()
