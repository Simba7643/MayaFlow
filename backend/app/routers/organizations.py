from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from ..config import settings
from ..database import get_db
from ..deps import current_user, require_tenant, TenantContext, ensure_writable, EXTERNAL_ROLES
from ..models import (
    Organization,
    Membership,
    User,
    Customer,
    Project,
    Task,
    ServiceRequest,
    ActivityLog,
    Document,
    serialize,
    utcnow,
)
from ..schemas import OrganizationInput, OrganizationPatch
from ..security import audit
from .auth import create_organization

router = APIRouter(tags=["Organizations and overview"])


@router.get("/orgs")
def list_organizations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    orgs = db.scalars(
        select(Organization)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(Membership.user_id == user.id, Membership.is_active.is_(True))
        .order_by(Organization.name)
    ).all()
    return {"items": serialize(orgs), "total": len(orgs), "page": 1, "page_size": len(orgs)}


@router.post("/orgs", status_code=201)
def new_organization(
    body: OrganizationInput, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    if settings.require_email_verification and not user.email_verified:
        raise HTTPException(403, "Verify your email before creating a workspace.")
    org = create_organization(db, user, body.model_dump())
    db.commit()
    return serialize(org)


@router.get("/orgs/{org_id}")
def get_organization(ctx: TenantContext = Depends(require_tenant("overview.read"))):
    return serialize(ctx.organization)


@router.patch("/orgs/{org_id}")
def update_organization(
    body: OrganizationPatch,
    ctx: TenantContext = Depends(require_tenant("settings.write")),
    db: Session = Depends(get_db),
):
    # Identity and account-management settings remain editable after trial expiration.
    values = body.model_dump(exclude_unset=True)
    if values.get("logo_document_id"):
        doc = db.scalar(
            select(Document).where(
                Document.id == values["logo_document_id"],
                Document.organization_id == ctx.organization.id,
                Document.archived_at.is_(None),
            )
        )
        if not doc or not doc.content_type.startswith("image/"):
            raise HTTPException(422, "Choose an image uploaded to this workspace.")
    for key, value in values.items():
        if value is None and key != "logo_document_id":
            raise HTTPException(422, f"{key} cannot be empty.")
        setattr(ctx.organization, key, value)
    audit(
        db,
        ctx.user.id,
        "organization.updated",
        ctx.organization.id,
        "organization",
        ctx.organization.id,
        {"fields": list(values)},
    )
    db.commit()
    return serialize(ctx.organization)


def date_range(query, model, date_from, date_to):
    if date_from:
        query = query.where(
            model.created_at >= datetime.combine(date_from, datetime.min.time(), timezone.utc)
        )
    if date_to:
        query = query.where(
            model.created_at
            < datetime.combine(date_to + timedelta(days=1), datetime.min.time(), timezone.utc)
        )
    return query


@router.get("/orgs/{org_id}/dashboard")
def dashboard(
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    ctx: TenantContext = Depends(require_tenant("overview.read")),
    db: Session = Depends(get_db),
):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Start date must precede end date.")
    org_id = ctx.organization.id

    def count(model, *conditions):
        query = (
            select(func.count())
            .select_from(model)
            .where(model.organization_id == org_id, *conditions)
        )
        if hasattr(model, "archived_at"):
            query = query.where(model.archived_at.is_(None))
        return db.scalar(date_range(query, model, date_from, date_to)) or 0

    metrics = {
        "customers": count(Customer) if "customers.read" in ctx.permissions else None,
        "active_projects": count(Project, Project.status.in_(["planned", "in_progress", "review"]))
        if "projects.read" in ctx.permissions
        else None,
        "pending_tasks": count(Task, Task.status != "done")
        if "tasks.read" in ctx.permissions
        else None,
        "completed_tasks": count(Task, Task.status == "done")
        if "tasks.read" in ctx.permissions
        else None,
        "employees": count(
            Membership, Membership.is_active.is_(True), Membership.role.not_in(EXTERNAL_ROLES)
        )
        if "members.read" in ctx.permissions
        else None,
        "open_requests": count(
            ServiceRequest, ServiceRequest.status.not_in(["completed", "cancelled"])
        )
        if "services.read" in ctx.permissions
        else None,
        "outstanding": None,
        "revenue": None,
    }
    revenue_trend = []
    if "finance.read" in ctx.permissions:
        from ..models_commercial import Invoice, Payment, Expense

        invoices = db.scalars(
            date_range(
                select(Invoice).where(
                    Invoice.organization_id == org_id,
                    Invoice.archived_at.is_(None),
                    Invoice.currency == ctx.organization.currency,
                    Invoice.status.not_in(["draft", "void", "cancelled"]),
                ),
                Invoice,
                date_from,
                date_to,
            )
        ).all()
        payments = db.scalars(
            date_range(
                select(Payment).where(
                    Payment.organization_id == org_id,
                    Payment.archived_at.is_(None),
                    Payment.currency == ctx.organization.currency,
                    Payment.status.in_(["recorded", "paid", "confirmed", "succeeded"]),
                ),
                Payment,
                date_from,
                date_to,
            )
        ).all()
        expenses = db.scalars(
            date_range(
                select(Expense).where(
                    Expense.organization_id == org_id,
                    Expense.archived_at.is_(None),
                    Expense.currency == ctx.organization.currency,
                ),
                Expense,
                date_from,
                date_to,
            )
        ).all()
        metrics["outstanding"] = str(
            sum((max(Decimal("0"), inv.total - inv.paid_amount) for inv in invoices), Decimal("0"))
        )
        metrics["revenue"] = str(sum((payment.amount for payment in payments), Decimal("0")))
        months = {}
        for payment in payments:
            month = payment.created_at.strftime("%Y-%m")
            months.setdefault(
                month, {"month": month, "revenue": Decimal("0"), "expenses": Decimal("0")}
            )["revenue"] += payment.amount
        for expense in expenses:
            month = expense.expense_date.strftime("%Y-%m")
            months.setdefault(
                month, {"month": month, "revenue": Decimal("0"), "expenses": Decimal("0")}
            )["expenses"] += expense.amount
        revenue_trend = serialize([months[key] for key in sorted(months)])
    status_rows = []
    if "projects.read" in ctx.permissions:
        status_query = date_range(
            select(Project.status, func.count())
            .where(Project.organization_id == org_id, Project.archived_at.is_(None))
            .group_by(Project.status),
            Project,
            date_from,
            date_to,
        )
        status_rows = [
            {"name": status, "value": count_} for status, count_ in db.execute(status_query)
        ]
    # Activity contains action + entity IDs only; narrow by entity-module read permissions.
    allowed_types = [
        module
        for module in [
            "customers",
            "projects",
            "tasks",
            "services",
            "finance",
            "agents",
            "documents",
        ]
        if f"{module}.read" in ctx.permissions
    ]
    activities = db.scalars(
        select(ActivityLog)
        .where(ActivityLog.organization_id == org_id, ActivityLog.entity_type.in_(allowed_types))
        .order_by(ActivityLog.created_at.desc())
        .limit(12)
    ).all()
    upcoming = []
    if "tasks.read" in ctx.permissions:
        upcoming = db.scalars(
            select(Task)
            .where(
                Task.organization_id == org_id,
                Task.archived_at.is_(None),
                Task.status != "done",
                Task.due_date.is_not(None),
            )
            .order_by(Task.due_date)
            .limit(8)
        ).all()
    return {
        "metrics": metrics,
        "revenue_trend": revenue_trend,
        "project_status": status_rows,
        "recent_activity": serialize(activities),
        "upcoming_tasks": serialize(upcoming),
        "organization": serialize(ctx.organization),
        "currency": ctx.organization.currency,
        "financial_scope": "Organization currency only; other currencies are listed separately in Finance.",
        "date_from": date_from,
        "date_to": date_to,
    }
