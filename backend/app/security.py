"""Password, opaque-session, audit and abuse-prevention primitives."""

from collections import defaultdict
from datetime import timedelta
from hashlib import sha256
from hmac import compare_digest
import secrets
import time
from threading import Lock
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from fastapi import HTTPException, Request, Response
from sqlalchemy.orm import Session
from .config import settings
from .models import AuditLog, ActivityLog, AuthSession, User, utcnow

hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, type=Type.ID)
DUMMY_HASH = hasher.hash("constant-time-authentication-dummy-not-a-user")
SESSION_COOKIE = "mayaflow_session"
CSRF_COOKIE = "mayaflow_csrf"
_local_buckets: dict[str, tuple[int, float]] = {}
_bucket_lock = Lock()


def token_digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def hash_password(password: str) -> str:
    return hasher.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    try:
        return hasher.verify(encoded, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def set_session(db: Session, user: User, response: Response) -> AuthSession:
    token, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
    session = AuthSession(
        user_id=user.id,
        token_hash=token_digest(token),
        csrf_token=csrf,
        expires_at=utcnow() + timedelta(hours=settings.session_hours),
    )
    db.add(session)
    options = dict(
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        max_age=settings.session_hours * 3600,
    )
    response.set_cookie(SESSION_COOKIE, token, httponly=True, **options)
    response.set_cookie(CSRF_COOKIE, csrf, httponly=False, **options)
    return session


def clear_session(response: Response):
    response.delete_cookie(
        SESSION_COOKIE, path="/", secure=settings.cookie_secure, httponly=True, samesite="lax"
    )
    response.delete_cookie(CSRF_COOKIE, path="/", secure=settings.cookie_secure, samesite="lax")


def audit(
    db: Session,
    actor_id: str | None,
    action: str,
    organization_id: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    details: dict | None = None,
):
    values = dict(
        actor_id=actor_id,
        action=action,
        organization_id=organization_id,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
    )
    db.add(AuditLog(**values))
    if organization_id:
        db.add(ActivityLog(**values))


def rate_limit(request: Request, bucket: str, limit: int, seconds: int, extra: str = ""):
    # Trust the reverse proxy to sanitize forwarding headers; never accept client X-Forwarded-For here.
    address = request.client.host if request.client else "unknown"
    key = f"mayaflow:limit:{bucket}:{token_digest(address + ':' + extra)}"
    if settings.redis_url:
        import redis

        try:
            client = redis.Redis.from_url(
                settings.redis_url, socket_connect_timeout=2, socket_timeout=2
            )
            # Lua makes INCR + initial EXPIRE atomic, including worker/process concurrency.
            count = int(
                client.eval(
                    "local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end; return n",
                    1,
                    key,
                    seconds,
                )
            )
        except redis.RedisError as exc:
            if settings.production:
                raise HTTPException(
                    503, "Authentication protection temporarily unavailable; please retry."
                ) from exc
            count = _local_limit(key, seconds)
    else:
        count = _local_limit(key, seconds)
    if count > limit:
        raise HTTPException(
            429, "Too many attempts. Please try again later.", headers={"Retry-After": str(seconds)}
        )


def _local_limit(key, seconds):
    now = time.monotonic()
    with _bucket_lock:
        if len(_local_buckets) > 5000:
            expired = [k for k, (_, until) in _local_buckets.items() if until <= now]
            for k in expired:
                _local_buckets.pop(k, None)
        count, until = _local_buckets.get(key, (0, now + seconds))
        if until <= now:
            count, until = 0, now + seconds
        _local_buckets[key] = count + 1, until
        return count + 1
