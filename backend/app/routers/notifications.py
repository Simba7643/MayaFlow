"""Per-recipient notifications with session-authorized real-time transport."""

import asyncio
import base64
import time
from hashlib import sha256
from urllib.parse import urlparse
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from pydantic import BaseModel, ConfigDict, Field, HttpUrl
from sqlalchemy import select, func, update, text
from sqlalchemy.orm import Session
from ..config import settings
from ..database import get_db, SessionLocal
from ..deps import current_user
from ..models import AuthSession, User, Membership, Organization, aware, serialize, utcnow
from ..models_operations import Notification, NotificationPreference, PushSubscription
from ..security import SESSION_COOKIE, token_digest, rate_limit

router = APIRouter(tags=["Notifications"])
_socket_connections: dict[str, int] = {}
SOCKET_INTERVAL_SECONDS = 5.0
MAX_SOCKETS_PER_SESSION = 3


def recipient_context(
    org_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    org = db.get(Organization, org_id)
    member = db.scalar(
        select(Membership).where(
            Membership.organization_id == org_id,
            Membership.user_id == user.id,
            Membership.is_active.is_(True),
        )
    )
    if not org or not org.is_active or not member:
        raise HTTPException(404, "Workspace not found.")
    db.info["organization_id"] = org_id
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.organization_id', :org, true)"), {"org": org_id})
    return user


class PreferencesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email_enabled: bool = True
    browser_enabled: bool = False
    categories: dict[str, bool] = Field(default_factory=dict, max_length=30)


@router.get("/orgs/{org_id}/notifications/preferences")
def preferences(
    org_id: str, user: User = Depends(recipient_context), db: Session = Depends(get_db)
):
    pref = db.scalar(
        select(NotificationPreference).where(
            NotificationPreference.organization_id == org_id,
            NotificationPreference.user_id == user.id,
        )
    )
    return (
        serialize(pref)
        if pref
        else {"email_enabled": True, "browser_enabled": False, "categories": {}}
    )


@router.patch("/orgs/{org_id}/notifications/preferences")
def update_preferences(
    org_id: str,
    body: PreferencesInput,
    user: User = Depends(recipient_context),
    db: Session = Depends(get_db),
):
    if body.browser_enabled and not (
        getattr(settings, "vapid_private_key", "") and getattr(settings, "vapid_public_key", "")
    ):
        raise HTTPException(
            503, "Browser push is not configured. Your administrator must add VAPID keys."
        )
    pref = db.scalar(
        select(NotificationPreference).where(
            NotificationPreference.organization_id == org_id,
            NotificationPreference.user_id == user.id,
        )
    )
    if pref is None:
        pref = NotificationPreference(organization_id=org_id, user_id=user.id)
        db.add(pref)
    for key, value in body.model_dump().items():
        setattr(pref, key, value)
    db.commit()
    return serialize(pref)


@router.get("/orgs/{org_id}/notifications/push-config")
def push_config(user: User = Depends(recipient_context)):
    public_key = getattr(settings, "vapid_public_key", "")
    return {
        "configured": bool(public_key and getattr(settings, "vapid_private_key", "")),
        "public_key": public_key,
    }


class PushInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    endpoint: HttpUrl
    keys: dict[str, str]


@router.post("/orgs/{org_id}/notifications/push-subscriptions", status_code=201)
def subscribe_push(
    org_id: str,
    body: PushInput,
    request: Request,
    user: User = Depends(recipient_context),
    db: Session = Depends(get_db),
):
    rate_limit(request, "push-subscribe", 10, 60, user.id)
    if not (
        getattr(settings, "vapid_public_key", "") and getattr(settings, "vapid_private_key", "")
    ):
        raise HTTPException(503, "Browser push is not configured.")
    # Browser push endpoints are not arbitrary HTTP destinations. Restrict the actual egress hosts.
    host = urlparse(str(body.endpoint)).hostname or ""
    approved = {
        "fcm.googleapis.com",
        "updates.push.services.mozilla.com",
        "web.push.apple.com",
        "wns2-db5p.notify.windows.com",
    }
    if (
        not (host in approved or host.endswith(".notify.windows.com"))
        or body.endpoint.scheme != "https"
        or body.endpoint.port not in {None, 443}
        or body.endpoint.username
        or body.endpoint.password
    ):
        raise HTTPException(422, "This browser's push service is not supported.")
    if set(body.keys) != {"p256dh", "auth"} or any(
        len(v) > 300 or not v for v in body.keys.values()
    ):
        raise HTTPException(422, "Invalid push subscription keys.")
    try:
        public = base64.urlsafe_b64decode(
            body.keys["p256dh"] + "=" * (-len(body.keys["p256dh"]) % 4)
        )
        auth = base64.urlsafe_b64decode(body.keys["auth"] + "=" * (-len(body.keys["auth"]) % 4))
        if len(public) != 65 or public[0] != 4 or len(auth) != 16:
            raise ValueError("Invalid key length")
    except (ValueError, TypeError):
        raise HTTPException(422, "Invalid browser push key format.")
    digest = sha256(str(body.endpoint).encode()).hexdigest()
    existing = db.scalar(select(PushSubscription).where(PushSubscription.endpoint_hash == digest))
    if existing and (existing.user_id != user.id or existing.organization_id != org_id):
        raise HTTPException(
            409,
            "This browser subscription belongs to a different workspace. Unsubscribe before switching.",
        )
    if existing:
        existing.keys = body.keys
        row = existing
    else:
        row = PushSubscription(
            organization_id=org_id,
            user_id=user.id,
            endpoint=str(body.endpoint),
            endpoint_hash=digest,
            keys=body.keys,
        )
        db.add(row)
    db.commit()
    return {"id": row.id, "message": "Browser registered for notifications."}


@router.delete("/orgs/{org_id}/notifications/push-subscriptions/{subscription_id}")
def unsubscribe_push(
    org_id: str,
    subscription_id: str,
    user: User = Depends(recipient_context),
    db: Session = Depends(get_db),
):
    row = db.scalar(
        select(PushSubscription).where(
            PushSubscription.id == subscription_id,
            PushSubscription.organization_id == org_id,
            PushSubscription.user_id == user.id,
        )
    )
    if not row:
        raise HTTPException(404, "Subscription not found.")
    db.delete(row)
    db.commit()
    return {"message": "Browser subscription removed."}


@router.get("/orgs/{org_id}/notifications")
@router.get("/portal/{org_id}/notifications")
def notifications(
    org_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    unread: bool = False,
    user: User = Depends(recipient_context),
    db: Session = Depends(get_db),
):
    clauses = [Notification.organization_id == org_id, Notification.user_id == user.id]
    unread_count = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(*clauses, Notification.is_read.is_(False))
    )
    if unread:
        clauses.append(Notification.is_read.is_(False))
    total = db.scalar(select(func.count()).select_from(Notification).where(*clauses))
    rows = db.scalars(
        select(Notification)
        .where(*clauses)
        .order_by(Notification.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": serialize(rows),
        "total": total,
        "unread_count": unread_count,
        "page": page,
        "page_size": page_size,
    }


@router.post("/orgs/{org_id}/notifications/read-all")
@router.post("/portal/{org_id}/notifications/read-all")
def read_all(org_id: str, user: User = Depends(recipient_context), db: Session = Depends(get_db)):
    db.execute(
        update(Notification)
        .where(
            Notification.organization_id == org_id,
            Notification.user_id == user.id,
            Notification.is_read.is_(False),
        )
        .values(is_read=True)
    )
    db.commit()
    return {"message": "All notifications marked as read."}


class ReadInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_read: bool


@router.patch("/orgs/{org_id}/notifications/{notification_id}")
@router.patch("/portal/{org_id}/notifications/{notification_id}")
def read_one(
    org_id: str,
    notification_id: str,
    body: ReadInput,
    user: User = Depends(recipient_context),
    db: Session = Depends(get_db),
):
    row = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.organization_id == org_id,
            Notification.user_id == user.id,
        )
    )
    if not row:
        raise HTTPException(404, "Notification not found.")
    row.is_read = body.is_read
    db.commit()
    return serialize(row)


def socket_snapshot(raw_token: str, org_id: str):
    with SessionLocal() as db:
        session = db.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == token_digest(raw_token), AuthSession.revoked_at.is_(None)
            )
        )
        if not session or aware(session.expires_at) <= utcnow():
            return None
        user = db.get(User, session.user_id)
        org = db.get(Organization, org_id)
        membership = db.scalar(
            select(Membership).where(
                Membership.organization_id == org_id,
                Membership.user_id == session.user_id,
                Membership.is_active.is_(True),
            )
        )
        if not user or not user.is_active or not org or not org.is_active or not membership:
            return None
        db.info["organization_id"] = org_id
        if db.bind.dialect.name == "postgresql":
            db.execute(
                text("SELECT set_config('app.organization_id', :org, true)"), {"org": org_id}
            )
        base = [Notification.organization_id == org_id, Notification.user_id == user.id]
        unread_count = db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(*base, Notification.is_read.is_(False))
        )
        latest = db.scalar(
            select(Notification.id).where(*base).order_by(Notification.updated_at.desc()).limit(1)
        )
        return {"type": "notifications.changed", "unread_count": unread_count, "latest_id": latest}


@router.websocket("/ws/notifications")
async def notification_socket(websocket: WebSocket, org_id: str):
    origin = websocket.headers.get("origin", "").rstrip("/")
    raw_token = websocket.cookies.get(SESSION_COOKIE, "")
    if origin not in settings.origins or not raw_token:
        await websocket.close(code=1008)
        return
    session_key = token_digest(raw_token)
    try:
        rate_limit(websocket, "notification-socket", 15, 60, session_key)
    except HTTPException:
        await websocket.close(code=1013)
        return
    snapshot = await asyncio.to_thread(socket_snapshot, raw_token, org_id)
    if snapshot is None:
        await websocket.close(code=1008)
        return
    # A process cap plus shared Redis handshake rate limit bounds sustained connections.
    # Each API process can hold at most three sockets for the same authenticated session.
    if _socket_connections.get(session_key, 0) >= MAX_SOCKETS_PER_SESSION:
        await websocket.close(code=1013)
        return
    _socket_connections[session_key] = _socket_connections.get(session_key, 0) + 1
    previous = None
    try:
        await websocket.accept()
        while True:
            tick = time.monotonic()
            snapshot = await asyncio.to_thread(socket_snapshot, raw_token, org_id)
            if snapshot is None:
                await websocket.close(code=1008)
                break
            if snapshot != previous:
                await websocket.send_json(snapshot)
                previous = snapshot
            else:
                await websocket.send_json({"type": "heartbeat"})
            try:
                message = await asyncio.wait_for(
                    websocket.receive_text(), timeout=SOCKET_INTERVAL_SECONDS
                )
                if len(message) > 1024:
                    await websocket.close(code=1009)
                    break
            except asyncio.TimeoutError:
                pass
            # Incoming ping floods never accelerate authorization or database polling.
            remaining = SOCKET_INTERVAL_SECONDS - (time.monotonic() - tick)
            if remaining > 0:
                await asyncio.sleep(remaining)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        active = _socket_connections.get(session_key, 1) - 1
        if active > 0:
            _socket_connections[session_key] = active
        else:
            _socket_connections.pop(session_key, None)
