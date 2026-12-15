"""Platform administration. Never exposes private tenant CRM/project/finance content."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, create_model, ValidationError, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..database import get_db
from ..deps import require_platform_admin
from ..models import AuditLog, Membership, Organization, User, ContactSubmission, aware, serialize
from ..models_commercial import (
    BillingTransaction,
    PlatformContent,
    Subscription,
    SubscriptionPlan,
    SubscriptionPrice,
)
from ..security import audit
from .finance import StrictBody, Money, Currency, now
from .billing import plan_json, billing_tenant_scope
from ..providers.payments import SUPPORTED_SUBSCRIPTION_CURRENCIES

router = APIRouter(tags=["Platform administration"])


def public_user(user):
    data = serialize(user)
    return {
        key: data.get(key)
        for key in [
            "id",
            "name",
            "email",
            "is_active",
            "email_verified",
            "is_platform_admin",
            "account_type",
            "last_login_at",
            "created_at",
        ]
    }


def public_org(org):
    data = serialize(org)
    return {
        key: data.get(key)
        for key in [
            "id",
            "name",
            "slug",
            "country",
            "industry",
            "is_active",
            "is_demo",
            "plan_slug",
            "subscription_status",
            "trial_ends_at",
            "subscription_ends_at",
            "created_at",
        ]
    }


def paginate(db, statement, model, serializer, page, page_size):
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(
        statement.order_by(model.created_at.desc(), model.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [serializer(row) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/admin/dashboard")
def admin_dashboard(
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
):
    end = (
        datetime.combine(to_date + timedelta(days=1), datetime.min.time(), timezone.utc)
        if to_date
        else now()
    )
    start = (
        datetime.combine(from_date, datetime.min.time(), timezone.utc)
        if from_date
        else end - timedelta(days=30)
    )
    if end <= start or end - start > timedelta(days=3660):
        raise HTTPException(422, "Choose a valid report range of at most ten years.")
    scalar = lambda model, *where: (
        db.scalar(select(func.count()).select_from(model).where(*where)) or 0
    )
    subscriptions = db.scalars(
        select(Subscription).where(
            Subscription.status == "active", Subscription.current_period_end > now()
        )
    ).all()
    mrr_by_currency = {}
    for sub in subscriptions:
        value = sub.unit_amount / Decimal(12) if sub.interval == "annual" else sub.unit_amount
        mrr_by_currency[sub.currency] = mrr_by_currency.get(sub.currency, Decimal(0)) + value
    payments = db.execute(
        select(
            BillingTransaction.currency,
            func.sum(BillingTransaction.amount - BillingTransaction.refunded_amount),
        )
        .where(
            BillingTransaction.created_at >= start,
            BillingTransaction.created_at < end,
            BillingTransaction.status.in_(["paid", "partially_refunded"]),
        )
        .group_by(BillingTransaction.currency)
    ).all()
    revenue_by_currency = {currency: str(amount or Decimal(0)) for currency, amount in payments}
    # Aggregate platform revenue only, never organizations' customer invoice or expense totals.
    recent = db.scalars(
        select(Organization).order_by(Organization.created_at.desc()).limit(8)
    ).all()
    registration_rows = (
        db.execute(select(User.created_at).where(User.created_at >= start, User.created_at < end))
        .scalars()
        .all()
    )
    acquisition = {}
    for created_at in registration_rows:
        label = created_at.strftime("%Y-%m-%d")
        acquisition[label] = acquisition.get(label, 0) + 1
    transaction_rows = db.scalars(
        select(BillingTransaction).where(
            BillingTransaction.created_at >= start,
            BillingTransaction.created_at < end,
            BillingTransaction.status.in_(["paid", "partially_refunded"]),
        )
    ).all()
    trend = {}
    for row in transaction_rows:
        key = (row.created_at.strftime("%Y-%m"), row.currency)
        trend[key] = trend.get(key, Decimal(0)) + row.amount - row.refunded_amount
    total_orgs = scalar(Organization)
    active = scalar(
        Organization,
        Organization.subscription_status == "active",
        Organization.subscription_ends_at > now(),
    )
    cancelled = scalar(Organization, Organization.subscription_status == "canceled")
    counts = {
        "users": scalar(User),
        "organizations": total_orgs,
        "active_subscriptions": active,
        "trial_accounts": scalar(
            Organization,
            Organization.subscription_status == "trialing",
            Organization.trial_ends_at > now(),
        ),
        "cancelled_subscriptions": cancelled,
        "failed_payments": scalar(
            Subscription, Subscription.status.in_(["past_due", "unpaid", "incomplete"])
        ),
        "transactions": scalar(
            BillingTransaction,
            BillingTransaction.created_at >= start,
            BillingTransaction.created_at < end,
        ),
        "new_registrations": len(registration_rows),
        "active_users": scalar(User, User.is_active.is_(True), User.last_login_at >= start),
        "mrr": str(mrr_by_currency.get("USD", Decimal(0)).quantize(Decimal(".01"))),
        "arr": str((mrr_by_currency.get("USD", Decimal(0)) * 12).quantize(Decimal(".01"))),
        "currency": "USD",
        "trial_to_paid_percent": round(active / total_orgs * 100, 2) if total_orgs else 0,
        "canceled_share_percent": round(cancelled / total_orgs * 100, 2) if total_orgs else 0,
    }
    return {
        "metrics": counts,
        **counts,
        "mrr_by_currency": {k: str(v.quantize(Decimal(".01"))) for k, v in mrr_by_currency.items()},
        "arr_by_currency": {
            k: str((v * 12).quantize(Decimal(".01"))) for k, v in mrr_by_currency.items()
        },
        "revenue_by_currency": revenue_by_currency,
        "revenue_trend": [
            {"month": month, "currency": currency, "revenue": str(value)}
            for (month, currency), value in sorted(trend.items())
        ],
        "registrations": [
            {"date": day, "count": count} for day, count in sorted(acquisition.items())
        ],
        "recent_organizations": [public_org(o) for o in recent],
        "definitions": {
            "mrr": "Active contracted recurring-equivalent amount. Currencies are kept separate. Chapa prepaid periods are annualized equivalents, not recurring mandates.",
            "trial_to_paid_percent": "Current active organizations divided by all registered organizations; not a cohort conversion metric.",
            "canceled_share_percent": "Current canceled organizations divided by all organizations; not period churn.",
            "active_users": "Active accounts with a login in the selected date range.",
        },
    }


@router.get("/admin/organizations")
def organizations(
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    q: str = "",
    status: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    statement = select(Organization)
    if q:
        statement = statement.where(
            Organization.name.ilike("%" + q.replace("%", "\\%") + "%", escape="\\")
        )
    if status:
        statement = statement.where(Organization.subscription_status == status)
    return paginate(db, statement, Organization, public_org, page, page_size)


@router.get("/admin/users")
def users(
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    q: str = "",
    status: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    statement = select(User)
    if q:
        pattern = "%" + q.replace("%", "\\%") + "%"
        statement = statement.where(
            or_(User.name.ilike(pattern, escape="\\"), User.email.ilike(pattern, escape="\\"))
        )
    if status in {"active", "suspended"}:
        statement = statement.where(User.is_active.is_(status == "active"))

    def user_json(row):
        data = public_user(row)
        memberships = db.execute(
            select(Membership, Organization.name)
            .join(Organization, Organization.id == Membership.organization_id)
            .where(Membership.user_id == row.id)
        ).all()
        data["memberships"] = [
            {
                "organization_id": member.organization_id,
                "organization_name": name,
                "role": member.role,
                "is_active": member.is_active,
            }
            for member, name in memberships
        ]
        return data

    return paginate(db, statement, User, user_json, page, page_size)


@router.get("/admin/subscriptions")
def subscriptions(
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    q: str = "",
    status: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    statement = select(Subscription).join(
        Organization, Organization.id == Subscription.organization_id
    )
    if q:
        statement = statement.where(
            Organization.name.ilike("%" + q.replace("%", "\\%") + "%", escape="\\")
        )
    if status:
        statement = statement.where(Subscription.status == status)

    def sub_json(row):
        org = db.get(Organization, row.organization_id)
        return {**serialize(row), "organization_name": org.name if org else ""}

    return paginate(db, statement, Subscription, sub_json, page, page_size)


@router.get("/admin/audit-logs")
def audit_logs(
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    q: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    statement = select(AuditLog).where(
        or_(
            AuditLog.action.like("admin.%"),
            AuditLog.action.like("billing.%"),
            AuditLog.organization_id.is_(None),
        )
    )
    if q:
        statement = statement.where(
            AuditLog.action.ilike("%" + q.replace("%", "\\%") + "%", escape="\\")
        )
    return paginate(db, statement, AuditLog, serialize, page, page_size)


class ActiveInput(StrictBody):
    is_active: bool
    reason: str = Field(default="", max_length=1000)


@router.patch("/admin/organizations/{identifier}")
def organization_status(
    identifier: str,
    payload: ActiveInput,
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    org = db.get(Organization, identifier)
    if not org:
        raise HTTPException(404, "Organization not found.")
    billing_tenant_scope(db, org.id)
    org.is_active = payload.is_active
    audit(
        db,
        user.id,
        "admin.organization.reactivated" if payload.is_active else "admin.organization.suspended",
        identifier,
        "organization",
        identifier,
        {"reason": payload.reason},
    )
    db.commit()
    return public_org(org)


@router.patch("/admin/users/{identifier}")
def user_status(
    identifier: str,
    payload: ActiveInput,
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    target = db.get(User, identifier)
    if not target:
        raise HTTPException(404, "User not found.")
    if user.id == identifier and not payload.is_active:
        raise HTTPException(409, "You cannot suspend your own administrator account.")
    target.is_active = payload.is_active
    audit(
        db,
        user.id,
        "admin.user.reactivated" if payload.is_active else "admin.user.suspended",
        None,
        "user",
        identifier,
        {"reason": payload.reason},
    )
    db.commit()
    return public_user(target)


class TrialExtension(StrictBody):
    days: int = Field(ge=1, le=365)
    reason: str = Field(min_length=10, max_length=1000)


@router.post("/admin/organizations/{identifier}/trial-extension")
def extend_trial(
    identifier: str,
    payload: TrialExtension,
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    org = db.scalar(select(Organization).where(Organization.id == identifier).with_for_update())
    if not org:
        raise HTTPException(404, "Organization not found.")
    if org.subscription_status not in {"trialing", "expired"}:
        raise HTTPException(
            409,
            "Only trial organizations can receive a trial extension. Paid billing changes use the provider workflow.",
        )
    billing_tenant_scope(db, org.id)
    current = aware(org.trial_ends_at) if org.trial_ends_at else now()
    org.trial_ends_at = max(current, now()) + timedelta(days=payload.days)
    org.subscription_status = "trialing"
    audit(
        db,
        user.id,
        "admin.trial.extended",
        identifier,
        "organization",
        identifier,
        {
            "days": payload.days,
            "reason": payload.reason,
            "trial_ends_at": org.trial_ends_at.isoformat(),
        },
    )
    db.commit()
    return public_org(org)


class PlanInput(StrictBody):
    slug: str = Field(pattern=r"^[a-z][a-z0-9-]{0,79}$")
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    monthly_price: Money | None = None
    annual_price: Money | None = None
    currency: Currency = "USD"
    employee_limit: int | None = Field(default=None, ge=1)
    ai_monthly_limit: int = Field(
        default=1000,
        ge=0,
        le=1000000,
        description="AI requests per UTC calendar month, including reserved pending requests.",
    )
    storage_limit_mb: int = Field(default=1024, ge=1, le=1000000000)
    trial_days: int = Field(default=30, ge=0, le=365)
    features: list[str] = Field(default_factory=list, max_length=100)
    entitlements: list[
        Literal[
            "customers",
            "projects",
            "tasks",
            "services",
            "finance",
            "agents",
            "reports",
            "documents",
            "ai",
            "news",
            "automations",
        ]
    ] = Field(default_factory=list, max_length=11)

    @field_validator("currency")
    @classmethod
    def supported_currency(cls, value):
        if value not in SUPPORTED_SUBSCRIPTION_CURRENCIES:
            raise ValueError(
                "Subscription billing supports "
                + ", ".join(sorted(SUPPORTED_SUBSCRIPTION_CURRENCIES))
                + ". Zero-decimal currencies require a dedicated adapter."
            )
        return value

    @field_validator("entitlements")
    @classmethod
    def unique_entitlements(cls, value):
        return list(dict.fromkeys(value))

    is_active: bool = True
    sort_order: int = Field(default=0, ge=0, le=10000)
    stripe_monthly_price_id: str | None = Field(default=None, pattern=r"^price_[A-Za-z0-9]+$")
    stripe_annual_price_id: str | None = Field(default=None, pattern=r"^price_[A-Za-z0-9]+$")


PlanPatch = create_model(
    "PlanPatch",
    __base__=StrictBody,
    **{key: (field.annotation | None, None) for key, field in PlanInput.model_fields.items()},
)


def remember_prices(db, plan):
    for interval, price_id, amount in [
        ("monthly", plan.stripe_monthly_price_id, plan.monthly_price),
        ("annual", plan.stripe_annual_price_id, plan.annual_price),
    ]:
        if price_id:
            if amount is None:
                raise HTTPException(
                    422, "A configured Stripe price requires a corresponding plan amount."
                )
            old = db.scalar(
                select(SubscriptionPrice).where(SubscriptionPrice.provider_price_id == price_id)
            )
            if old:
                if (
                    old.plan_slug != plan.slug
                    or old.interval != interval
                    or old.amount != amount
                    or old.currency != plan.currency
                ):
                    raise HTTPException(
                        409,
                        "Stripe prices are immutable. Configure a new price ID when changing its amount, currency or interval.",
                    )
            else:
                db.add(
                    SubscriptionPrice(
                        provider_price_id=price_id,
                        plan_slug=plan.slug,
                        interval=interval,
                        amount=amount,
                        currency=plan.currency,
                    )
                )
                db.flush()


@router.get("/admin/plans")
def admin_plans(user: User = Depends(require_platform_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(SubscriptionPlan).order_by(SubscriptionPlan.sort_order)).all()
    return {
        "items": [plan_json(p, admin=True) for p in rows],
        "total": len(rows),
        "page": 1,
        "page_size": len(rows) or 25,
    }


@router.post("/admin/plans", status_code=201)
def create_plan(
    payload: PlanInput, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)
):
    plan = SubscriptionPlan(**payload.model_dump())
    db.add(plan)
    try:
        db.flush()
        remember_prices(db, plan)
        audit(db, user.id, "admin.plan.created", None, "plan", plan.id, {"slug": plan.slug})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This plan slug or provider price is already in use.")
    return plan_json(plan, admin=True)


@router.patch("/admin/plans/{identifier}")
def update_plan(
    identifier: str,
    payload: PlanPatch,
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    plan = db.get(SubscriptionPlan, identifier)
    if not plan:
        raise HTTPException(404, "Plan not found.")
    changes = payload.model_dump(exclude_unset=True)
    if "slug" in changes and changes["slug"] != plan.slug:
        raise HTTPException(
            409, "Plan slugs remain stable for existing subscriptions. Create a new plan instead."
        )
    values = {key: getattr(plan, key) for key in PlanInput.model_fields}
    values.update(changes)
    try:
        values = PlanInput.model_validate(values).model_dump()
    except ValidationError as exc:
        raise HTTPException(422, str(exc.errors()[0]["msg"]))
    remember_prices(db, plan)
    for key, value in values.items():
        setattr(plan, key, value)
    remember_prices(db, plan)
    audit(db, user.id, "admin.plan.updated", None, "plan", plan.id, {"fields": list(changes)})
    db.commit()
    return plan_json(plan, admin=True)


class ContentInput(StrictBody):
    kind: Literal["announcement", "faq", "support", "product_update"] = "announcement"
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20000)
    is_published: bool = False
    sort_order: int = Field(default=0, ge=0, le=10000)


ContentPatch = create_model(
    "ContentPatch",
    __base__=StrictBody,
    **{key: (field.annotation | None, None) for key, field in ContentInput.model_fields.items()},
)


@router.get("/public/content")
def public_content(
    kind: str = "",
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
):
    statement = select(PlatformContent).where(PlatformContent.is_published.is_(True))
    if kind:
        statement = statement.where(PlatformContent.kind == kind)
    return paginate(db, statement, PlatformContent, serialize, page, page_size)


@router.get("/admin/content")
def admin_content(
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    return paginate(db, select(PlatformContent), PlatformContent, serialize, page, page_size)


@router.post("/admin/content", status_code=201)
def create_content(
    payload: ContentInput,
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    record = PlatformContent(**payload.model_dump())
    db.add(record)
    db.flush()
    audit(db, user.id, "admin.content.created", None, "platform_content", record.id)
    db.commit()
    return serialize(record)


@router.patch("/admin/content/{identifier}")
def edit_content(
    identifier: str,
    payload: ContentPatch,
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    record = db.get(PlatformContent, identifier)
    if not record:
        raise HTTPException(404, "Content not found.")
    values = {key: getattr(record, key) for key in ContentInput.model_fields}
    values.update(payload.model_dump(exclude_unset=True))
    try:
        values = ContentInput.model_validate(values).model_dump()
    except ValidationError as exc:
        raise HTTPException(422, str(exc.errors()[0]["msg"]))
    for key, value in values.items():
        setattr(record, key, value)
    audit(db, user.id, "admin.content.updated", None, "platform_content", record.id)
    db.commit()
    return serialize(record)


@router.delete("/admin/content/{identifier}")
def delete_content(
    identifier: str, user: User = Depends(require_platform_admin), db: Session = Depends(get_db)
):
    record = db.get(PlatformContent, identifier)
    if not record:
        raise HTTPException(404, "Content not found.")
    audit(db, user.id, "admin.content.deleted", None, "platform_content", identifier)
    db.delete(record)
    db.commit()
    return {"ok": True}


@router.get("/admin/transactions")
def billing_transactions(
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    q: str = "",
    status: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    statement = select(BillingTransaction).join(
        Organization, Organization.id == BillingTransaction.organization_id
    )
    if q:
        statement = statement.where(
            Organization.name.ilike("%" + q.replace("%", "\\%") + "%", escape="\\")
        )
    if status:
        statement = statement.where(BillingTransaction.status == status)

    def receipt(row):
        org = db.get(Organization, row.organization_id)
        return {**serialize(row), "organization_name": org.name if org else ""}

    return paginate(db, statement, BillingTransaction, receipt, page, page_size)


@router.get("/admin/support")
def support_submissions(
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
    q: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
):
    statement = select(ContactSubmission)
    if q:
        pattern = "%" + q.replace("%", "\\%") + "%"
        statement = statement.where(
            or_(
                ContactSubmission.name.ilike(pattern, escape="\\"),
                ContactSubmission.email.ilike(pattern, escape="\\"),
                ContactSubmission.company.ilike(pattern, escape="\\"),
            )
        )
    return paginate(db, statement, ContactSubmission, serialize, page, page_size)
