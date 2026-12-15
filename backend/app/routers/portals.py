"""Customer/agent portal. All row scopes are derived from the authenticated user."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import Field, EmailStr
from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.orm import Session
from ..config import settings
from ..database import get_db
from ..deps import current_user, ensure_writable, organization_entitlements
from ..models import (
    Comment,
    Customer,
    Document,
    Membership,
    Organization,
    Project,
    Service,
    ServiceRequest,
    User,
    serialize,
)
from ..models_commercial import Agent, Commission, Invoice, Quotation, Referral
from ..security import audit
from .finance import StrictBody, Id, now, scoped, render_invoice_pdf, invoice_json

router = APIRouter(tags=["External portal"])


@dataclass
class PortalContext:
    user: User
    organization: Organization
    membership: Membership
    customers: list[Customer]
    agent: Agent | None


def require_portal(
    org_id: str, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    org = db.get(Organization, org_id)
    member = db.scalar(
        select(Membership).where(
            Membership.organization_id == org_id,
            Membership.user_id == user.id,
            Membership.is_active.is_(True),
            Membership.role.in_(["customer", "agent"]),
        )
    )
    if not org or not org.is_active or not member:
        raise HTTPException(404, "Portal organization not found.")
    if (
        request.method not in {"GET", "HEAD", "OPTIONS"}
        and settings.require_email_verification
        and not user.email_verified
    ):
        raise HTTPException(403, "Verify your email address before changing portal data.")
    db.info["organization_id"] = org_id
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.organization_id', :org, true)"), {"org": org_id})
    customers = (
        db.scalars(
            select(Customer).where(
                Customer.organization_id == org_id,
                Customer.portal_user_id == user.id,
                Customer.archived_at.is_(None),
            )
        ).all()
        if member.role == "customer"
        else []
    )
    agent = (
        db.scalar(
            select(Agent).where(
                Agent.organization_id == org_id,
                Agent.user_id == user.id,
                Agent.archived_at.is_(None),
                Agent.status == "active",
            )
        )
        if member.role == "agent"
        else None
    )
    if member.role == "agent" and agent is None:
        raise HTTPException(403, "Your agent profile is awaiting organization approval.")
    return PortalContext(user, org, member, list(customers), agent)


def portal_write_guard(db, ctx, module):
    ensure_writable(db, ctx.organization)
    entitlements = organization_entitlements(db, ctx.organization)
    if entitlements is not None and module not in entitlements:
        raise HTTPException(
            402,
            f"The organization plan does not enable {module}. Existing portal records remain available to view.",
        )


def require_customer(ctx):
    if ctx.membership.role != "customer" or not ctx.customers:
        raise HTTPException(403, "A linked customer account is required.")


def customer_ids(ctx):
    return [x.id for x in ctx.customers]


def safe_fields(obj, names):
    source = serialize(obj)
    return {key: source[key] for key in names if key in source}


def portal_serialize(db, resource, row):
    if resource == "projects":
        return safe_fields(
            row,
            [
                "id",
                "name",
                "description",
                "start_date",
                "due_date",
                "priority",
                "status",
                "progress",
                "created_at",
            ],
        )
    if resource == "service_requests":
        return safe_fields(
            row,
            [
                "id",
                "service_id",
                "title",
                "description",
                "status",
                "feedback",
                "rating",
                "created_at",
                "updated_at",
            ],
        )
    if resource == "services":
        return safe_fields(row, ["id", "name", "description", "price", "currency", "is_available"])
    if resource == "invoices":
        result = invoice_json(db, row)
        for key in ["created_by", "organization_id", "archived_at"]:
            result.pop(key, None)
        return result
    if resource == "quotations":
        return safe_fields(
            row,
            [
                "id",
                "title",
                "description",
                "amount",
                "currency",
                "status",
                "valid_until",
                "terms",
                "created_at",
            ],
        )
    if resource == "commissions":
        return safe_fields(
            row,
            [
                "id",
                "referral_id",
                "amount",
                "currency",
                "status",
                "rule_description",
                "approved_at",
                "payout_reference",
                "paid_at",
                "created_at",
            ],
        )
    if resource == "referrals":
        return safe_fields(row, ["id", "name", "email", "phone", "notes", "status", "created_at"])
    if resource == "documents":
        return safe_fields(
            row,
            [
                "id",
                "filename",
                "content_type",
                "size_bytes",
                "entity_type",
                "entity_id",
                "created_at",
            ],
        )
    return serialize(row)


def portal_statements(db, ctx):
    org = ctx.organization.id
    ids = customer_ids(ctx)
    projects = select(Project.id).where(
        Project.organization_id == org, Project.customer_id.in_(ids), Project.archived_at.is_(None)
    )
    requests = select(ServiceRequest.id).where(
        ServiceRequest.organization_id == org,
        ServiceRequest.customer_id.in_(ids),
        ServiceRequest.archived_at.is_(None),
    )
    customer_scopes = {
        "projects": (Project, Project.customer_id.in_(ids)),
        "service_requests": (ServiceRequest, ServiceRequest.customer_id.in_(ids)),
        "invoices": (Invoice, and_(Invoice.customer_id.in_(ids), Invoice.status != "draft")),
        "quotations": (
            Quotation,
            and_(Quotation.customer_id.in_(ids), Quotation.status != "draft"),
        ),
        "documents": (
            Document,
            and_(
                Document.portal_visible.is_(True),
                or_(
                    and_(Document.entity_type == "project", Document.entity_id.in_(projects)),
                    and_(
                        Document.entity_type.in_(["request", "service_request"]),
                        Document.entity_id.in_(requests),
                    ),
                    and_(Document.entity_type == "customer", Document.entity_id.in_(ids)),
                ),
            ),
        ),
    }
    scopes = {
        "services": (Service, and_(Service.is_published.is_(True), Service.is_available.is_(True)))
    }
    if ctx.membership.role == "customer":
        scopes.update(customer_scopes)
    if ctx.agent:
        scopes["referrals"] = (Referral, Referral.agent_id == ctx.agent.id)
        scopes["commissions"] = (Commission, Commission.agent_id == ctx.agent.id)
    return {
        name: (
            model,
            select(model).where(
                model.organization_id == org, model.archived_at.is_(None), condition
            ),
        )
        for name, (model, condition) in scopes.items()
    }


@router.get("/portal/organizations")
def portal_organizations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Organization, Membership)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(
            Membership.user_id == user.id,
            Membership.role.in_(["customer", "agent"]),
            Membership.is_active.is_(True),
            Organization.is_active.is_(True),
        )
    ).all()
    items = [
        {
            "id": org.id,
            "organization_id": org.id,
            "name": org.name,
            "role": member.role,
            "currency": org.currency,
            "is_demo": org.is_demo,
        }
        for org, member in rows
    ]
    return {"items": items, "total": len(items), "page": 1, "page_size": len(items) or 25}


@router.get("/portal/directory")
def portal_directory(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    q: str = Query("", max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
):
    # Enrollment discovery exposes only businesses that explicitly opt in through settings.
    statement = select(Organization).where(Organization.is_active.is_(True))
    if q:
        statement = statement.where(
            Organization.name.ilike("%" + q.replace("%", "\\%") + "%", escape="\\")
        )
    # Portable JSON boolean handling (SQLite in tests, PostgreSQL in deployment).
    statement = statement.where(
        Organization.settings_json["accept_agent_applications"].as_boolean().is_(True)
    )
    count = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(Organization.name).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "items": [safe_fields(o, ["id", "name", "industry", "country"]) for o in rows],
        "total": count,
        "page": page,
        "page_size": page_size,
    }


@router.get("/portal/profile")
def profile(user: User = Depends(current_user)):
    return safe_fields(user, ["id", "name", "email", "account_type", "email_verified"])


class ProfileInput(StrictBody):
    name: str = Field(min_length=1, max_length=160)


@router.patch("/portal/profile")
def update_profile(
    payload: ProfileInput, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    user.name = payload.name
    audit(db, user.id, "profile.updated")
    db.commit()
    return profile(user)


@router.get("/portal/{org_id}/overview")
def overview(
    org_id: str, ctx: PortalContext = Depends(require_portal), db: Session = Depends(get_db)
):
    result = {
        "role": ctx.membership.role,
        "organization": safe_fields(
            ctx.organization, ["id", "name", "industry", "currency", "timezone", "is_demo"]
        ),
        "projects": [],
        "service_requests": [],
        "invoices": [],
        "quotations": [],
        "services": [],
        "referrals": [],
        "commissions": [],
        "documents": [],
        "pagination": {},
    }
    for resource, (model, statement) in portal_statements(db, ctx).items():
        count = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
        rows = db.scalars(statement.order_by(model.created_at.desc()).limit(100)).all()
        result[resource] = [portal_serialize(db, resource, row) for row in rows]
        result["pagination"][resource] = {"total": count, "page": 1, "page_size": 100}
    if ctx.agent:
        result["agent"] = safe_fields(
            ctx.agent,
            ["id", "name", "email", "phone", "bio", "referral_code", "commission_rate", "status"],
        )
        result["referral_url"] = (
            settings.public_url.rstrip("/") + "/register?ref=" + ctx.agent.referral_code
        )
    return result


@router.get("/portal/{org_id}/records/{resource}")
def portal_records(
    org_id: str,
    resource: str,
    ctx: PortalContext = Depends(require_portal),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
):
    scoped_statements = portal_statements(db, ctx)
    resource = resource.replace("-", "_")
    if resource not in scoped_statements:
        raise HTTPException(404, "Portal module not found.")
    model, statement = scoped_statements[resource]
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(model.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "items": [portal_serialize(db, resource, row) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


class ServiceRequestInput(StrictBody):
    title: str = Field(min_length=1, max_length=220)
    description: str = Field(default="", max_length=10000)
    service_id: Id | None = None


@router.post("/portal/{org_id}/service-requests", status_code=201)
def create_request(
    org_id: str,
    payload: ServiceRequestInput,
    ctx: PortalContext = Depends(require_portal),
    db: Session = Depends(get_db),
):
    require_customer(ctx)
    portal_write_guard(db, ctx, "services")
    if len(ctx.customers) != 1:
        raise HTTPException(
            409,
            "Multiple customer profiles are linked to your account. Ask the organization to select one portal profile before requesting a service.",
        )
    if payload.service_id:
        service = scoped(db, Service, org_id, payload.service_id)
        if not service.is_published or not service.is_available:
            raise HTTPException(404, "Service not available.")
    record = ServiceRequest(
        organization_id=org_id, customer_id=ctx.customers[0].id, **payload.model_dump()
    )
    db.add(record)
    db.flush()
    audit(db, ctx.user.id, "portal.service_request.created", org_id, "service_request", record.id)
    db.commit()
    return portal_serialize(db, "service_requests", record)


class FeedbackInput(StrictBody):
    feedback: str = Field(default="", max_length=5000)
    rating: int = Field(ge=1, le=5)


@router.patch("/portal/{org_id}/service-requests/{identifier}/feedback")
def feedback(
    org_id: str,
    identifier: str,
    payload: FeedbackInput,
    ctx: PortalContext = Depends(require_portal),
    db: Session = Depends(get_db),
):
    require_customer(ctx)
    portal_write_guard(db, ctx, "services")
    record = scoped(db, ServiceRequest, org_id, identifier, lock=True)
    if record.customer_id not in customer_ids(ctx):
        raise HTTPException(404, "Service request not found.")
    if record.status != "completed":
        raise HTTPException(409, "Feedback is available after the service is completed.")
    record.feedback, record.rating = payload.feedback, payload.rating
    audit(db, ctx.user.id, "portal.feedback.submitted", org_id, "service_request", identifier)
    db.commit()
    return portal_serialize(db, "service_requests", record)


class DecisionInput(StrictBody):
    decision: Literal["approved", "rejected"]


@router.post("/portal/{org_id}/quotations/{identifier}/decision")
def quotation_decision(
    org_id: str,
    identifier: str,
    payload: DecisionInput,
    ctx: PortalContext = Depends(require_portal),
    db: Session = Depends(get_db),
):
    require_customer(ctx)
    portal_write_guard(db, ctx, "finance")
    record = scoped(db, Quotation, org_id, identifier, lock=True)
    if record.customer_id not in customer_ids(ctx):
        raise HTTPException(404, "Quotation not found.")
    if record.status != "sent":
        raise HTTPException(409, "This quotation is not awaiting a decision.")
    if record.valid_until and record.valid_until < date.today():
        raise HTTPException(409, "This quotation has expired; ask for an updated quotation.")
    record.status, record.decided_by, record.decided_at = payload.decision, ctx.user.id, now()
    if record.service_request_id and payload.decision == "approved":
        request = scoped(db, ServiceRequest, org_id, record.service_request_id)
        if request.status in {"submitted", "quoted"}:
            request.status = "approved"
    audit(db, ctx.user.id, "portal.quotation." + payload.decision, org_id, "quotation", identifier)
    db.commit()
    return portal_serialize(db, "quotations", record)


@router.get("/portal/{org_id}/invoices/{identifier}/pdf")
def portal_invoice_pdf(
    org_id: str,
    identifier: str,
    ctx: PortalContext = Depends(require_portal),
    db: Session = Depends(get_db),
):
    require_customer(ctx)
    invoice = scoped(db, Invoice, org_id, identifier)
    if invoice.customer_id not in customer_ids(ctx) or invoice.status == "draft":
        raise HTTPException(404, "Invoice not found.")
    return Response(
        render_invoice_pdf(db, invoice, ctx.organization),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="invoice-{invoice.number or invoice.id}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/portal/{org_id}/documents/{identifier}/download")
def download_document(
    org_id: str,
    identifier: str,
    ctx: PortalContext = Depends(require_portal),
    db: Session = Depends(get_db),
):
    require_customer(ctx)
    _, statement = portal_statements(db, ctx)["documents"]
    document = db.scalar(statement.where(Document.id == identifier))
    if not document:
        raise HTTPException(404, "Document not found.")
    root = Path(settings.upload_dir).resolve()
    path = (root / document.storage_key).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(404, "Document file is unavailable.")
    return FileResponse(
        path,
        media_type=document.content_type,
        filename=document.filename,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


class ReferralInput(StrictBody):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    phone: str = Field(default="", max_length=40)
    notes: str = Field(default="", max_length=5000)


@router.post("/portal/{org_id}/referrals", status_code=201)
def create_referral(
    org_id: str,
    payload: ReferralInput,
    ctx: PortalContext = Depends(require_portal),
    db: Session = Depends(get_db),
):
    portal_write_guard(db, ctx, "agents")
    if not ctx.agent:
        raise HTTPException(403, "An approved agent account is required.")
    record = Referral(organization_id=org_id, agent_id=ctx.agent.id, **payload.model_dump())
    db.add(record)
    db.flush()
    audit(db, ctx.user.id, "portal.referral.submitted", org_id, "referral", record.id)
    db.commit()
    return portal_serialize(db, "referrals", record)


class AgentApplication(StrictBody):
    phone: str = Field(default="", max_length=40)
    bio: str = Field(default="", max_length=3000)


@router.post("/portal/{org_id}/apply", status_code=201)
def apply(
    org_id: str,
    payload: AgentApplication,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if settings.require_email_verification and not user.email_verified:
        raise HTTPException(403, "Verify your email before applying.")
    org = db.get(Organization, org_id)
    if (
        not org
        or not org.is_active
        or not org.settings_json.get("accept_agent_applications", False)
    ):
        raise HTTPException(404, "This organization is not accepting agent applications.")
    ensure_writable(db, org)
    entitlements = organization_entitlements(db, org)
    if entitlements is not None and "agents" not in entitlements:
        raise HTTPException(402, "This organization’s plan does not support agent applications.")
    db.info["organization_id"] = org_id
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.organization_id', :org, true)"), {"org": org_id})
    member = db.scalar(
        select(Membership).where(
            Membership.organization_id == org_id, Membership.user_id == user.id
        )
    )
    if member:
        raise HTTPException(
            409, "You already have a membership or pending application in this organization."
        )
    if db.scalar(
        select(Agent).where(
            Agent.organization_id == org_id,
            or_(Agent.user_id == user.id, Agent.email == user.email),
        )
    ):
        raise HTTPException(
            409, "An agent invitation or application already exists for your account."
        )
    record = Agent(
        organization_id=org_id,
        user_id=user.id,
        name=user.name,
        email=user.email,
        status="pending",
        **payload.model_dump(),
    )
    db.add(record)
    db.add(Membership(organization_id=org_id, user_id=user.id, role="agent", is_active=False))
    db.flush()
    audit(db, user.id, "agent.application.created", org_id, "agent", record.id)
    db.commit()
    return {
        "id": record.id,
        "status": "pending",
        "message": "Application submitted. The organization must approve your access.",
    }


def validate_message_target(db, ctx, entity_type, entity_id):
    require_customer(ctx)
    if entity_type == "project":
        target = scoped(db, Project, ctx.organization.id, entity_id)
    elif entity_type == "request":
        target = scoped(db, ServiceRequest, ctx.organization.id, entity_id)
    else:
        raise HTTPException(422, "Messages can be associated with a project or service request.")
    if target.customer_id not in customer_ids(ctx):
        raise HTTPException(404, "Conversation not found.")


@router.get("/portal/{org_id}/messages")
def messages(
    org_id: str,
    entity_type: Literal["project", "request"],
    entity_id: str,
    ctx: PortalContext = Depends(require_portal),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
):
    validate_message_target(db, ctx, entity_type, entity_id)
    statement = select(Comment).where(
        Comment.organization_id == org_id,
        Comment.entity_type == entity_type,
        Comment.entity_id == entity_id,
        Comment.portal_visible.is_(True),
        Comment.archived_at.is_(None),
    )
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    comments = db.scalars(
        statement.order_by(Comment.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [
            {**safe_fields(c, ["id", "body", "created_at"]), "from_me": c.author_id == ctx.user.id}
            for c in comments
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


class MessageInput(StrictBody):
    entity_type: Literal["project", "request"]
    entity_id: Id
    body: str = Field(min_length=1, max_length=10000)


@router.post("/portal/{org_id}/messages", status_code=201)
def send_message(
    org_id: str,
    payload: MessageInput,
    ctx: PortalContext = Depends(require_portal),
    db: Session = Depends(get_db),
):
    portal_write_guard(db, ctx, "projects" if payload.entity_type == "project" else "services")
    validate_message_target(db, ctx, payload.entity_type, payload.entity_id)
    record = Comment(
        organization_id=org_id, author_id=ctx.user.id, portal_visible=True, **payload.model_dump()
    )
    db.add(record)
    db.flush()
    audit(db, ctx.user.id, "portal.message.created", org_id, payload.entity_type, payload.entity_id)
    db.commit()
    return {**safe_fields(record, ["id", "body", "created_at"]), "from_me": True}


class AgentProfileInput(StrictBody):
    phone: str = Field(default="", max_length=40)
    bio: str = Field(default="", max_length=3000)


@router.patch("/portal/{org_id}/agent-profile")
def update_agent_profile(
    org_id: str,
    payload: AgentProfileInput,
    ctx: PortalContext = Depends(require_portal),
    db: Session = Depends(get_db),
):
    if not ctx.agent:
        raise HTTPException(403, "An approved agent account is required.")
    ctx.agent.phone, ctx.agent.bio = payload.phone, payload.bio
    audit(db, ctx.user.id, "portal.agent_profile.updated", org_id, "agent", ctx.agent.id)
    db.commit()
    return safe_fields(
        ctx.agent,
        ["id", "name", "email", "phone", "bio", "referral_code", "commission_rate", "status"],
    )


@router.get("/public/referrals/{code}")
def public_referral_info(code: str, request: Request, db: Session = Depends(get_db)):
    from ..security import rate_limit
    from ..referrals import referral_agent

    if len(code) < 8 or len(code) > 32:
        raise HTTPException(422, "This referral link is invalid or no longer active.")
    rate_limit(request, "referral-info", 30, 60)
    agent, org = referral_agent(db, code)
    return {
        "agent_name": agent.name,
        "organization_name": org.name,
        "shared_fields": ["name", "email"],
        "message": "You can choose to share your name and email with this agent and organization during registration.",
    }
