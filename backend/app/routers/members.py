
from datetime import timedelta
import secrets
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, delete, text
from sqlalchemy.orm import Session
from ..config import settings
from ..database import get_db
from ..deps import (
    current_user,
    require_tenant,
    TenantContext,
    ensure_writable,
    role_permissions,
    BUILTIN_ROLES,
    ALL_PERMISSIONS,
    EXTERNAL_ROLES,
)
from ..models import (
    User,
    Membership,
    Organization,
    Role,
    Permission,
    RolePermission,
    Invitation,
    Customer,
    aware,
    utcnow,
    serialize,
    uuidstr,
)
from ..schemas import InvitationInput, MemberPatch, RoleInput, RolePatch
from ..security import audit, token_digest

router = APIRouter(tags=["People and permissions"])


def validate_role(db, ctx, name, existing=None):
    if name == "owner" and (ctx.membership.role != "owner" or not existing):
        raise HTTPException(403, "Only an owner may grant ownership to an existing team member.")
    if existing and existing.role == "owner" and ctx.membership.role != "owner":
        raise HTTPException(403, "Only an owner may manage another owner.")
    if name not in BUILTIN_ROLES:
        role = db.scalar(
            select(Role).where(Role.organization_id == ctx.organization.id, Role.name == name)
        )
        if not role:
            raise HTTPException(422, "Select a role from this workspace.")
    probe = Membership(organization_id=ctx.organization.id, role=name)
    target_permissions = role_permissions(db, probe)
    if target_permissions - ctx.permissions:
        raise HTTPException(403, "You cannot grant permissions that your role does not have.")


def check_seats(db, org_id, role, include_invitations=False, current_email=None):
    if role in EXTERNAL_ROLES:
        return
    from ..models_commercial import SubscriptionPlan

    # Serialize seat allocation across invite acceptance and member reactivation.
    org = db.scalar(select(Organization).where(Organization.id == org_id).with_for_update())
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.slug == org.plan_slug))
    if not plan or plan.employee_limit is None:
        return
    members = (
        db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(
                Membership.organization_id == org_id,
                Membership.is_active.is_(True),
                Membership.role.not_in(EXTERNAL_ROLES),
            )
        )
        or 0
    )
    pending = 0
    if include_invitations:
        query = select(func.count(func.distinct(Invitation.email))).where(
            Invitation.organization_id == org_id,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > utcnow(),
            Invitation.role.not_in(EXTERNAL_ROLES),
        )
        if current_email:
            query = query.where(Invitation.email != current_email)
        pending = db.scalar(query) or 0
    if members + pending >= plan.employee_limit:
        raise HTTPException(
            402, "This plan's configured team capacity is reached. Change the plan in Billing."
        )


@router.get("/orgs/{org_id}/members")
def list_members(
    q: str = "",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: TenantContext = Depends(require_tenant("members.read")),
    db: Session = Depends(get_db),
):
    query = (
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.organization_id == ctx.organization.id,
            Membership.is_active.is_(True),
        )
    )
    if q:
        query = query.where(User.name.ilike(f"%{q[:200]}%") | User.email.ilike(f"%{q[:200]}%"))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(User.name).offset((page - 1) * page_size).limit(page_size))
    return {
        "items": [
            {
                **serialize(member),
                "name": user.name,
                "email": user.email,
                "last_login_at": serialize(user.last_login_at),
            }
            for member, user in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.patch("/orgs/{org_id}/members/{member_id}")
def update_member(
    member_id: str,
    body: MemberPatch,
    ctx: TenantContext = Depends(require_tenant("members.write")),
    db: Session = Depends(get_db),
):
    member = db.scalar(
        select(Membership)
        .where(Membership.id == member_id, Membership.organization_id == ctx.organization.id)
        .with_for_update()
    )
    if not member:
        raise HTTPException(404, "Team member not found.")
    data = body.model_dump(exclude_unset=True)
    # Security revocation and seat reduction remain available after paid access expires.
    # Reactivation, role edits and department edits still require writable access.
    if data != {"is_active": False}:
        ensure_writable(db, ctx.organization)
    if any(value is None for value in data.values()):
        raise HTTPException(422, "Member fields cannot be null.")
    validate_role(db, ctx, data.get("role", member.role), member)
    if member.role in EXTERNAL_ROLES or data.get("role") in EXTERNAL_ROLES:
        if data.get("role", member.role) != member.role:
            raise HTTPException(
                422,
                "External portal roles cannot be converted to internal staff. Use a separate invitation and explicit access review.",
            )
    if member.role == "owner" and (
        data.get("role", "owner") != "owner" or data.get("is_active") is False
    ):
        owners = db.scalar(
            select(func.count())
            .select_from(Membership)
            .where(
                Membership.organization_id == ctx.organization.id,
                Membership.role == "owner",
                Membership.is_active.is_(True),
            )
        )
        if owners <= 1:
            raise HTTPException(409, "A workspace must retain an active owner.")
    if not member.is_active and data.get("is_active"):
        check_seats(db, ctx.organization.id, data.get("role", member.role))
    for key, value in data.items():
        setattr(member, key, value)
    audit(
        db,
        ctx.user.id,
        "member.updated",
        ctx.organization.id,
        "membership",
        member.id,
        {"fields": list(data)},
    )
    db.commit()
    return serialize(member)


@router.get("/orgs/{org_id}/invitations")
def list_invitations(
    ctx: TenantContext = Depends(require_tenant("members.read")), db: Session = Depends(get_db)
):
    items = db.scalars(
        select(Invitation)
        .where(Invitation.organization_id == ctx.organization.id)
        .order_by(Invitation.created_at.desc())
    ).all()
    return {"items": serialize(items), "total": len(items), "page": 1, "page_size": len(items)}


@router.post("/orgs/{org_id}/invitations", status_code=201)
def invite_member(
    body: InvitationInput,
    ctx: TenantContext = Depends(require_tenant("members.write")),
    db: Session = Depends(get_db),
):
    from ..operations import queue_email

    ensure_writable(db, ctx.organization)
    validate_role(db, ctx, body.role)
    email = str(body.email).lower()
    existing = db.scalar(
        select(Membership)
        .join(User, User.id == Membership.user_id)
        .where(Membership.organization_id == ctx.organization.id, User.email == email)
    )

    if existing and existing.is_active:
        raise HTTPException(
            409,
            "This account is already an active member of the workspace.",
        )

    if existing and (
        existing.role in EXTERNAL_ROLES or body.role in EXTERNAL_ROLES
    ) and existing.role != body.role:
        raise HTTPException(
            422,
            "External portal roles cannot be converted to internal staff.",
        )

    if body.customer_id:
        customer = db.scalar(
            select(Customer).where(
                Customer.id == body.customer_id,
                Customer.organization_id == ctx.organization.id,
                Customer.archived_at.is_(None),
            )
        )
        if not customer or body.role != "customer" or customer.portal_user_id:
            raise HTTPException(
                422, "Choose an unlinked customer in this workspace for a customer invitation."
            )
    check_seats(db, ctx.organization.id, body.role, include_invitations=True, current_email=email)
    for prior in db.scalars(
        select(Invitation).where(
            Invitation.organization_id == ctx.organization.id,
            Invitation.email == email,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
    ):
        prior.revoked_at = utcnow()
    raw = secrets.token_urlsafe(48)
    invitation = Invitation(
        id=uuidstr(),
        organization_id=ctx.organization.id,
        email=email,
        role=body.role,
        department=body.department,
        customer_id=body.customer_id,
        invited_by=ctx.user.id,
        token_hash=token_digest(raw),
        expires_at=utcnow() + timedelta(days=7),
    )
    db.add(invitation)
    link = f"{settings.public_url.rstrip('/')}/accept-invitation?token={raw}"
    queue_email(
        db,
        email,
        f"Join {ctx.organization.name} on MayaFlow",
        f"You have been invited as {body.role} to {ctx.organization.name}.\n\nAccept within 7 days:\n{link}\n\nSign in or register using {email}.",
        f"invitation-{invitation.id}",
    )
    audit(db, ctx.user.id, "invitation.created", ctx.organization.id, "invitation", invitation.id)
    db.commit()
    return {
        **serialize(invitation),
        "message": "Invitation email queued.",
        "delivery": "smtp" if settings.email_configured else "development_outbox",
    }


@router.delete("/orgs/{org_id}/invitations/{invitation_id}")
def revoke_invitation(
    invitation_id: str,
    ctx: TenantContext = Depends(require_tenant("members.write")),
    db: Session = Depends(get_db),
):
    invitation = db.scalar(
        select(Invitation).where(
            Invitation.id == invitation_id, Invitation.organization_id == ctx.organization.id
        )
    )
    if not invitation or invitation.accepted_at:
        raise HTTPException(404, "Pending invitation not found.")
    invitation.revoked_at = utcnow()
    audit(db, ctx.user.id, "invitation.revoked", ctx.organization.id, "invitation", invitation.id)
    db.commit()
    return {"message": "Invitation revoked."}


def valid_invitation(db, token, lock=False):
    query = select(Invitation).where(Invitation.token_hash == token_digest(token))
    invitation = db.scalar(query.with_for_update() if lock else query)
    if (
        not invitation
        or invitation.accepted_at
        or invitation.revoked_at
        or aware(invitation.expires_at) <= utcnow()
    ):
        raise HTTPException(404, "This invitation is unavailable or has expired.")
    org = db.get(Organization, invitation.organization_id)
    if not org or not org.is_active:
        raise HTTPException(404, "This invitation is unavailable.")
    return invitation, org


@router.get("/invitations/{token}")
def invitation_info(token: str, db: Session = Depends(get_db)):
    invitation, org = valid_invitation(db, token)
    return {
        "organization_name": org.name,
        "role": invitation.role,
        "email": invitation.email,
        "expires_at": serialize(invitation.expires_at),
    }


@router.post("/invitations/{token}/accept")
def accept_invitation(
    token: str, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    invitation, org = valid_invitation(db, token, lock=True)
    if user.email.lower() != invitation.email.lower():
        raise HTTPException(403, "Sign in with the email address that received this invitation.")
    ensure_writable(db, org)
    db.info["organization_id"] = org.id
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.organization_id', :org, true)"), {"org": org.id})

    existing = db.scalar(
        select(Membership).where(
            Membership.organization_id == org.id,
            Membership.user_id == user.id,
        )
    )

    if existing and existing.is_active:
        raise HTTPException(
            409, "This account is already an active member of the workspace."
        )

    check_seats(db, org.id, invitation.role)

    if existing:
        member = existing
        member.role = invitation.role
        member.department = invitation.department
        member.is_active = True
    else:
        member = Membership(
            organization_id=org.id,
            user_id=user.id,
            role=invitation.role,
            department=invitation.department,
        )
        db.add(member)

    if invitation.role == "customer":
        if invitation.customer_id:
            customer = db.scalar(
                select(Customer).where(
                    Customer.id == invitation.customer_id,
                    Customer.organization_id == org.id,
                    Customer.archived_at.is_(None),
                )
            )
            if not customer or customer.portal_user_id:
                raise HTTPException(
                    409, "The customer record has changed. Request a fresh invitation."
                )
            customer.portal_user_id = user.id
        else:
            db.add(
                Customer(
                    organization_id=org.id,
                    name=user.name,
                    email=user.email,
                    kind="individual",
                    portal_user_id=user.id,
                )
            )

    if invitation.role == "agent":
        from ..models_commercial import Agent

        agent = db.scalar(
            select(Agent).where(
                Agent.organization_id == org.id,
                Agent.email == user.email,
                Agent.archived_at.is_(None),
            )
        )
        if not agent:
            agent = Agent(organization_id=org.id, name=user.name, email=user.email)
            db.add(agent)
        agent.user_id, agent.status = user.id, "active"

    invitation.accepted_at = utcnow()
    user.email_verified = True

    # Notify active workspace owners when an employee accepts an invitation.
    if member.role == "employee":
        from ..operations import notify

        db.flush()

        owners = db.scalars(
            select(Membership.user_id).where(
                Membership.organization_id == org.id,
                Membership.role == "owner",
                Membership.is_active.is_(True),
            )
        ).all()

        for owner_id in owners:
            notify(
                db,
                org.id,
                owner_id,
                "Employee joined your workspace",
                f"{user.name} has accepted the invitation and joined your workspace.",
                "/workspace/notifications",
                event_key=f"employee_joined:{invitation.id}:{owner_id}",
            )

    audit(db, user.id, "invitation.accepted", org.id, "membership")
    db.commit()
    return {
        "message": "Invitation accepted.",
        "organization_id": org.id,
        "role": member.role,
        "membership": serialize(member),
    }


@router.get("/orgs/{org_id}/roles")
def list_roles(
    ctx: TenantContext = Depends(require_tenant("roles.read")), db: Session = Depends(get_db)
):
    builtins = [
        {
            "id": name,
            "name": name,
            "description": "Built-in role",
            "permissions": sorted(perms),
            "is_builtin": True,
        }
        for name, perms in BUILTIN_ROLES.items()
    ]
    custom = []
    for role in db.scalars(select(Role).where(Role.organization_id == ctx.organization.id)):
        custom.append(
            {
                **serialize(role),
                "permissions": list(
                    db.scalars(
                        select(RolePermission.permission_id).where(
                            RolePermission.role_id == role.id
                        )
                    )
                ),
                "is_builtin": False,
            }
        )
    return {
        "items": builtins + custom,
        "total": len(builtins) + len(custom),
        "page": 1,
        "page_size": len(builtins) + len(custom),
        "available_permissions": sorted(ALL_PERMISSIONS & ctx.permissions),
    }


def assign_role_permissions(db, role, permissions, ctx):
    perms = set(permissions)
    if perms - ALL_PERMISSIONS or perms - ctx.permissions:
        raise HTTPException(403, "Only recognized permissions that you hold may be granted.")
    db.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
    for value in perms:
        if not db.get(Permission, value):
            db.add(Permission(id=value, description=value.replace(".", ": ")))
    db.flush()
    db.add_all([RolePermission(role_id=role.id, permission_id=value) for value in perms])


@router.post("/orgs/{org_id}/roles", status_code=201)
def create_role(
    body: RoleInput,
    ctx: TenantContext = Depends(require_tenant("roles.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    if body.name in BUILTIN_ROLES or db.scalar(
        select(Role).where(Role.organization_id == ctx.organization.id, Role.name == body.name)
    ):
        raise HTTPException(409, "This role name already exists.")
    role = Role(
        id=uuidstr(),
        organization_id=ctx.organization.id,
        name=body.name,
        description=body.description,
    )
    db.add(role)
    db.flush()
    assign_role_permissions(db, role, body.permissions, ctx)
    audit(db, ctx.user.id, "role.created", ctx.organization.id, "role", role.id)
    db.commit()
    return {**serialize(role), "permissions": body.permissions}


@router.patch("/orgs/{org_id}/roles/{role_id}")
def update_role(
    role_id: str,
    body: RolePatch,
    ctx: TenantContext = Depends(require_tenant("roles.write")),
    db: Session = Depends(get_db),
):
    ensure_writable(db, ctx.organization)
    role = db.scalar(
        select(Role).where(Role.id == role_id, Role.organization_id == ctx.organization.id)
    )
    if not role:
        raise HTTPException(404, "Custom role not found. Built-in roles are immutable.")
    if body.description is not None:
        role.description = body.description
    if body.permissions is not None:
        assign_role_permissions(db, role, body.permissions, ctx)
    audit(db, ctx.user.id, "role.updated", ctx.organization.id, "role", role.id)
    db.commit()
    return {
        **serialize(role),
        "permissions": list(
            db.scalars(
                select(RolePermission.permission_id).where(RolePermission.role_id == role.id)
            )
        ),
    }
