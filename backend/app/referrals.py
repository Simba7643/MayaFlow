"""Resolve a deliberately public referral code without bypassing tenant RLS."""

from fastapi import HTTPException
from sqlalchemy import select, text
from .models import Organization, Membership, User
from .models_commercial import PublicReferralCode, Agent
from .deps import organization_entitlements, ensure_writable


def referral_agent(db, code):
    route = db.get(PublicReferralCode, code)
    if not route:
        raise HTTPException(422, "This referral link is invalid or no longer active.")
    db.info["organization_id"] = route.organization_id
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.organization_id', :org, true)"),
            {"org": route.organization_id},
        )
    org = db.get(Organization, route.organization_id)
    agent = db.scalar(
        select(Agent).where(
            Agent.id == route.agent_id,
            Agent.organization_id == route.organization_id,
            Agent.referral_code == code,
            Agent.status == "active",
            Agent.archived_at.is_(None),
        )
    )
    if not org or not org.is_active or not agent:
        raise HTTPException(422, "This referral link is invalid or no longer active.")
    if agent.user_id:
        user = db.get(User, agent.user_id)
        member = db.scalar(
            select(Membership.id).where(
                Membership.organization_id == org.id,
                Membership.user_id == agent.user_id,
                Membership.role == "agent",
                Membership.is_active.is_(True),
            )
        )
        if not user or not user.is_active or not member:
            raise HTTPException(422, "This referral link is invalid or no longer active.")
    entitlements = organization_entitlements(db, org)
    if entitlements is not None and "agents" not in entitlements:
        raise HTTPException(422, "This referral link is not currently accepting registrations.")
    try:
        ensure_writable(db, org)
    except HTTPException:
        raise HTTPException(422, "This referral link is not currently accepting registrations.")
    return agent, org
