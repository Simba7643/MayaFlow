from dataclasses import dataclass
from hmac import compare_digest
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from .config import settings
from .database import get_db
from .models import User, AuthSession, Organization, Membership, Role, RolePermission, aware, utcnow
from .security import SESSION_COOKIE, token_digest

MODULES = (
    "customers",
    "projects",
    "tasks",
    "services",
    "members",
    "roles",
    "finance",
    "agents",
    "settings",
    "billing",
    "documents",
    "notifications",
)
ALL_PERMISSIONS = {f"{module}.{action}" for module in MODULES for action in ("read", "write")} | {
    "overview.read",
    "reports.read",
    "ai.use",
    "ai.read",
    "ai.write",
    "news.read",
    "news.write",
}
READ_PERMISSIONS = {p for p in ALL_PERMISSIONS if p.endswith(".read")}
BUILTIN_ROLES = {
    "owner": ALL_PERMISSIONS,
    "admin": ALL_PERMISSIONS,
    "manager": ALL_PERMISSIONS - {"roles.write", "settings.write", "billing.write"},
    "employee": {
        "overview.read",
        "customers.read",
        "projects.read",
        "tasks.read",
        "tasks.write",
        "services.read",
        "documents.read",
        "documents.write",
        "members.read",
        "notifications.read",
        "notifications.write",
        "ai.use",
        "ai.read",
        "ai.write",
        "news.read",
        "news.write",
    },
    "finance": {
        "overview.read",
        "customers.read",
        "projects.read",
        "finance.read",
        "finance.write",
        "reports.read",
        "billing.read",
        "documents.read",
        "documents.write",
        "members.read",
        "notifications.read",
        "notifications.write",
        "ai.use",
        "ai.read",
        "ai.write",
        "news.read",
        "news.write",
    },
    "sales": {
        "overview.read",
        "customers.read",
        "customers.write",
        "projects.read",
        "tasks.read",
        "tasks.write",
        "services.read",
        "agents.read",
        "agents.write",
        "documents.read",
        "documents.write",
        "notifications.read",
        "notifications.write",
        "ai.use",
        "ai.read",
        "ai.write",
        "news.read",
        "news.write",
    },
    "support": {
        "overview.read",
        "customers.read",
        "projects.read",
        "tasks.read",
        "tasks.write",
        "services.read",
        "services.write",
        "documents.read",
        "documents.write",
        "notifications.read",
        "notifications.write",
        "ai.use",
        "ai.read",
        "ai.write",
        "news.read",
        "news.write",
    },
    "customer": set(),
    "agent": set(),
}
EXTERNAL_ROLES = {"customer", "agent"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass
class TenantContext:
    user: User
    organization: Organization
    membership: Membership
    permissions: set[str]
    entitlements: set[str] | None = None


def role_permissions(db: Session, membership: Membership) -> set[str]:
    if membership.role in BUILTIN_ROLES:
        return set(BUILTIN_ROLES[membership.role])
    role = db.scalar(
        select(Role).where(
            Role.organization_id == membership.organization_id, Role.name == membership.role
        )
    )
    if not role:
        return set()
    return (
        set(
            db.scalars(
                select(RolePermission.permission_id).where(RolePermission.role_id == role.id)
            ).all()
        )
        & ALL_PERMISSIONS
    )


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    raw = request.cookies.get(SESSION_COOKIE, "")
    if not raw:
        raise HTTPException(401, "Please sign in to continue.")
    session = db.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == token_digest(raw), AuthSession.revoked_at.is_(None)
        )
    )
    if not session or aware(session.expires_at) <= utcnow():
        raise HTTPException(401, "Your session expired. Please sign in again.")
    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        raise HTTPException(401, "This account is not available.")
    if request.method not in SAFE_METHODS:
        supplied = request.headers.get("X-CSRF-Token", "")
        if not supplied or not compare_digest(supplied, session.csrf_token):
            raise HTTPException(
                403, "Security token missing or expired. Refresh the page and try again."
            )
    request.state.session = session
    request.state.user = user
    return user


ACCOUNT_MODULES = {"billing", "settings", "members", "roles", "notifications"}


def organization_entitlements(db: Session, organization: Organization) -> set[str] | None:
    """None means an eligible trial; active paid plans use configured entitlements."""
    if organization.subscription_status != "active":
        return None
    from .models_commercial import SubscriptionPlan

    plan = db.scalar(
        select(SubscriptionPlan).where(SubscriptionPlan.slug == organization.plan_slug)
    )
    return set(getattr(plan, "entitlements", []) or []) if plan else set()


def check_entitlement(ctx: TenantContext, module: str):
    if (
        module not in ACCOUNT_MODULES
        and ctx.entitlements is not None
        and module not in ctx.entitlements
    ):
        raise HTTPException(
            402,
            f"Your plan does not include {module}. Existing records remain available to view and export; choose a suitable plan in Billing to enable changes.",
        )


def check_plan_entitlement(db: Session, ctx: TenantContext, module: str):
    check_entitlement(ctx, module)


def check_permission(ctx: TenantContext, permission: str, enforce_plan: bool = True):
    if permission and permission not in ctx.permissions:
        raise HTTPException(403, "Your role does not have permission for this action.")
    if enforce_plan and (permission.endswith(".write") or permission == "ai.use"):
        check_entitlement(ctx, permission.split(".")[0])


def require_tenant(permission: str):
    def dependency(
        org_id: str,
        request: Request,
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ) -> TenantContext:
        organization = db.get(Organization, org_id)
        membership = db.scalar(
            select(Membership).where(
                Membership.organization_id == org_id,
                Membership.user_id == user.id,
                Membership.is_active.is_(True),
            )
        )
        if not organization or not membership:
            raise HTTPException(404, "Workspace not found.")
        if not organization.is_active:
            raise HTTPException(403, "This workspace is suspended. Contact support.")
        if membership.role in EXTERNAL_ROLES:
            raise HTTPException(403, "Use the external portal for this account.")
        db.info["organization_id"] = org_id
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(
                text("SELECT set_config('app.organization_id', :org, true)"), {"org": org_id}
            )
        ctx = TenantContext(
            user,
            organization,
            membership,
            role_permissions(db, membership),
            organization_entitlements(db, organization),
        )
        check_permission(ctx, permission, enforce_plan=request.method not in SAFE_METHODS)
        if (
            request.method not in SAFE_METHODS
            and settings.require_email_verification
            and not user.email_verified
        ):
            raise HTTPException(403, "Verify your email address before changing workspace data.")
        return ctx

    return dependency


def require_platform_admin(user: User = Depends(current_user)) -> User:
    if not user.is_platform_admin:
        raise HTTPException(403, "Platform administrator access required.")
    return user


def ensure_writable(db: Session, organization: Organization):
    if not organization.is_active:
        raise HTTPException(403, "This workspace is suspended.")
    now = utcnow()
    if (
        organization.subscription_status == "trialing"
        and organization.trial_ends_at
        and aware(organization.trial_ends_at) > now
    ):
        return
    if (
        organization.subscription_status == "active"
        and organization.subscription_ends_at
        and aware(organization.subscription_ends_at) > now
    ):
        return
    raise HTTPException(
        402,
        "Your workspace is read-only. Choose a subscription in Billing to restore editing. Your data is preserved.",
    )
