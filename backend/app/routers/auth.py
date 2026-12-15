from datetime import timedelta
import re
import secrets
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select, update, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..config import settings
from ..database import get_db
from ..deps import current_user, role_permissions
from ..models import (
    User,
    Membership,
    Organization,
    AuthToken,
    AuthSession,
    aware,
    utcnow,
    serialize,
    uuidstr,
)
from ..schemas import RegisterInput, LoginInput, EmailInput, TokenInput, ResetPasswordInput
from ..security import (
    audit,
    hash_password,
    verify_password,
    token_digest,
    set_session,
    clear_session,
    rate_limit,
    DUMMY_HASH,
    SESSION_COOKIE,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def create_organization(db, user, data):
    slug = re.sub(r"[^a-z0-9]+", "-", data["name"].lower()).strip("-")[:140] or "workspace"
    from ..models_commercial import SubscriptionPlan, Subscription

    plan_slug = data.get("plan_slug", "professional")
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.slug == plan_slug))
    trial_days = plan.trial_days if plan else 30
    org = Organization(
        id=uuidstr(),
        **data,
        slug=f"{slug}-{secrets.token_hex(4)}",
        trial_ends_at=utcnow() + timedelta(days=trial_days),
    )
    db.add(org)
    db.flush()
    db.info["organization_id"] = org.id
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.organization_id', :org, true)"), {"org": org.id})
    db.add(Membership(organization_id=org.id, user_id=user.id, role="owner"))
    db.add(
        Subscription(
            organization_id=org.id,
            plan_slug=plan_slug,
            status="trialing",
            current_period_start=utcnow(),
            current_period_end=org.trial_ends_at,
            currency=plan.currency if plan else "USD",
        )
    )
    audit(db, user.id, "organization.created", org.id, "organization", org.id)
    return org


def session_payload(db, user, csrf):
    memberships = []
    rows = db.execute(
        select(Membership, Organization)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(Membership.user_id == user.id, Membership.is_active.is_(True))
    ).all()
    for member, org in rows:
        memberships.append(
            {
                **serialize(member),
                "organization_name": org.name,
                "permissions": sorted(role_permissions(db, member)),
                "is_demo": org.is_demo,
                "is_active": org.is_active,
            }
        )
    return {
        "user": serialize(user),
        "memberships": memberships,
        "csrf_token": csrf,
        "email_configured": settings.email_configured,
        "verification_required": settings.require_email_verification and not user.email_verified,
    }


def issue_token(db, user, kind):
    from ..operations import queue_email

    # Revoke previous outstanding token of same kind without exposing whether an account exists.
    db.execute(
        update(AuthToken)
        .where(AuthToken.user_id == user.id, AuthToken.kind == kind, AuthToken.used_at.is_(None))
        .values(used_at=utcnow())
    )
    raw = secrets.token_urlsafe(48)
    ttl = timedelta(hours=1 if kind == "reset" else 24)
    db.add(
        AuthToken(
            user_id=user.id, kind=kind, token_hash=token_digest(raw), expires_at=utcnow() + ttl
        )
    )
    page = "reset-password" if kind == "reset" else "verify-email"
    subject = "Reset your MayaFlow password" if kind == "reset" else "Verify your MayaFlow email"
    body = f"Hello {user.name},\n\n{subject}:\n{settings.public_url.rstrip('/')}/{page}?token={raw}\n\nThis link expires in {'one hour' if kind == 'reset' else '24 hours'}. If you did not request this, ignore this email."
    queue_email(db, user.email, subject, body, f"auth-{kind}-{token_digest(raw)}")


@router.post("/register", status_code=201)
def register(
    body: RegisterInput, request: Request, response: Response, db: Session = Depends(get_db)
):
    if not settings.registration_enabled:
        raise HTTPException(403, "Registration is currently closed.")
    rate_limit(request, "register", 15, 3600)
    email = str(body.email).lower()
    referral = None
    if body.referral_code:
        from ..referrals import referral_agent

        referral = referral_agent(db, body.referral_code)
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(
            409, "An account with this email already exists. Sign in or reset your password."
        )
    user = User(
        id=uuidstr(),
        name=body.name.strip(),
        email=email,
        password_hash=hash_password(body.password),
        account_type=body.account_type,
    )
    db.add(user)
    db.flush()
    if body.account_type in {"individual", "organization"}:
        name = (
            body.organization_name.strip()
            if body.account_type == "organization"
            else f"{user.name}'s workspace"
        )
        org = create_organization(
            db,
            user,
            {
                "name": name,
                "plan_slug": "individual" if body.account_type == "individual" else "professional",
            },
        )
    issue_token(db, user, "verify")
    session = set_session(db, user, response)
    audit(db, user.id, "user.registered")
    if referral:
        # Flush the newly created personal workspace's activity before switching RLS scope.
        db.flush()
        from ..models_commercial import Referral
        from ..referrals import referral_agent

        agent, referral_org = referral_agent(db, body.referral_code)
        lead = Referral(
            organization_id=referral_org.id,
            agent_id=agent.id,
            name=user.name,
            email=user.email,
            status="submitted",
            notes="Registered through an agent referral link with explicit name/email sharing consent.",
        )
        db.add(lead)
        db.flush()
        audit(
            db,
            user.id,
            "referral.registration_consented",
            referral_org.id,
            "referral",
            lead.id,
            {"consent": "name_and_email", "agent_id": agent.id, "source": "registration"},
        )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists.") from exc
    return session_payload(db, user, session.csrf_token)


@router.post("/login")
def login(body: LoginInput, request: Request, response: Response, db: Session = Depends(get_db)):
    email = str(body.email).lower()
    rate_limit(request, "login-ip", 60, 900)
    rate_limit(request, "login-account", 12, 900, email)
    user = db.scalar(select(User).where(User.email == email))
    valid = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if not user or not valid or not user.is_active:
        raise HTTPException(401, "Email or password is incorrect.")
    old = request.cookies.get(SESSION_COOKIE)
    if old:
        db.execute(
            update(AuthSession)
            .where(AuthSession.token_hash == token_digest(old))
            .values(revoked_at=utcnow())
        )
    user.last_login_at = utcnow()
    session = set_session(db, user, response)
    audit(db, user.id, "user.login")
    db.commit()
    return session_payload(db, user, session.csrf_token)


@router.get("/me")
def me(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return session_payload(db, user, request.state.session.csrf_token)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    request.state.session.revoked_at = utcnow()
    db.commit()
    clear_session(response)
    return {"message": "Signed out."}


@router.post("/forgot-password")
def forgot_password(body: EmailInput, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, "forgot-ip", 20, 3600)
    rate_limit(request, "forgot-account", 3, 3600, str(body.email).lower())
    user = db.scalar(
        select(User).where(User.email == str(body.email).lower(), User.is_active.is_(True))
    )
    if user:
        issue_token(db, user, "reset")
        db.commit()
    return {
        "message": "If this email has an account, password reset instructions have been queued."
    }


def get_token(db, raw, kind):
    token = db.scalar(
        select(AuthToken)
        .where(AuthToken.token_hash == token_digest(raw), AuthToken.kind == kind)
        .with_for_update()
    )
    if not token or token.used_at or aware(token.expires_at) <= utcnow():
        raise HTTPException(400, "This link is invalid or expired. Request a new one.")
    user = db.get(User, token.user_id)
    if not user or not user.is_active:
        raise HTTPException(400, "This link is invalid or expired.")
    return token, user


@router.post("/reset-password")
def reset_password(
    body: ResetPasswordInput, request: Request, response: Response, db: Session = Depends(get_db)
):
    rate_limit(request, "reset-password", 15, 3600)
    token, user = get_token(db, body.token, "reset")
    user.password_hash = hash_password(body.password)
    token.used_at = utcnow()
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    audit(db, user.id, "user.password_reset")
    db.commit()
    clear_session(response)
    return {"message": "Password updated. Sign in with your new password."}


@router.post("/verify-email")
def verify_email(body: TokenInput, request: Request, db: Session = Depends(get_db)):
    rate_limit(request, "verify-email", 30, 3600)
    token, user = get_token(db, body.token, "verify")
    user.email_verified = True
    token.used_at = utcnow()
    db.commit()
    return {"message": "Email verified. You can now use your workspace."}


@router.post("/resend-verification")
def resend_verification(
    request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    if user.email_verified:
        return {"message": "Your email is already verified."}
    rate_limit(request, "resend-verification", 3, 3600, user.id)
    issue_token(db, user, "verify")
    db.commit()
    return {"message": "A fresh verification email has been queued."}
