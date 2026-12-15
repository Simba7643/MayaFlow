"""Normalized finance, referral and subscription records.

Money uses fixed-point Decimal columns. Provider events contain identifiers and outcomes,
never gateway secrets or full payment card payloads.
"""

from __future__ import annotations
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Record:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class TenantRecord(Record):
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class InvoiceSequence(Base):
    __tablename__ = "invoice_sequences"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    next_number: Mapped[int] = mapped_column(Integer, default=1)


class Invoice(TenantRecord, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("organization_id", "number", name="uq_invoice_org_number"),
        CheckConstraint(
            "total >= 0 AND paid_amount >= 0 AND paid_amount <= total", name="ck_invoice_amounts"
        ),
    )
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), index=True)
    number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    title: Mapped[str] = mapped_column(String(200), default="Invoice")
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    tax: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    customer_name: Mapped[str] = mapped_column(String(200), default="")
    customer_email: Mapped[str] = mapped_column(String(254), default="")
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class InvoiceItem(TenantRecord, Base):
    __tablename__ = "invoice_items"
    __table_args__ = (
        CheckConstraint(
            "quantity > 0 AND unit_price >= 0 AND tax_rate >= 0 AND tax_rate <= 100",
            name="ck_invoice_item_values",
        ),
    )
    invoice_id: Mapped[str] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), index=True
    )
    description: Mapped[str] = mapped_column(String(500))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("1"))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("0"))
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    tax: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2))


class Payment(TenantRecord, Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("organization_id", "reference", name="uq_payment_reference"),
        CheckConstraint("amount > 0", name="ck_payment_positive"),
    )
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3))
    method: Mapped[str] = mapped_column(String(32), default="bank_transfer")
    reference: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(32), default="recorded")
    recorded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str] = mapped_column(Text, default="")


class Expense(TenantRecord, Base):
    __tablename__ = "expenses"
    __table_args__ = (CheckConstraint("amount > 0", name="ck_expense_positive"),)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(100), default="General")
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    expense_date: Mapped[date] = mapped_column(Date, default=date.today)
    vendor: Mapped[str] = mapped_column(String(200), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    recorded_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class Quotation(TenantRecord, Base):
    __tablename__ = "quotations"
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), index=True)
    service_request_id: Mapped[str | None] = mapped_column(
        ForeignKey("service_requests.id"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    terms: Mapped[str] = mapped_column(Text, default="")
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Agent(TenantRecord, Base):
    __tablename__ = "agents"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_agent_org_user"),
        UniqueConstraint("organization_id", "email", name="uq_agent_org_email"),
    )
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(254))
    phone: Mapped[str] = mapped_column(String(40), default="")
    bio: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="invited", index=True)
    referral_code: Mapped[str] = mapped_column(
        String(32), default=lambda: uuid4().hex[:16], unique=True
    )
    commission_rate: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("0"))
    notes: Mapped[str] = mapped_column(Text, default="")


class PublicReferralCode(Base):
    """Public-code routing only; no tenant content and no implicit membership access."""

    __tablename__ = "public_referral_codes"
    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), unique=True)


@event.listens_for(Agent, "after_insert")
def register_public_referral_code(mapper, connection, target):
    connection.execute(
        PublicReferralCode.__table__.insert().values(
            code=target.referral_code, organization_id=target.organization_id, agent_id=target.id
        )
    )


class Referral(TenantRecord, Base):
    __tablename__ = "referrals"
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(254))
    phone: Mapped[str] = mapped_column(String(40), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="submitted", index=True)


class Commission(TenantRecord, Base):
    __tablename__ = "commissions"
    __table_args__ = (CheckConstraint("amount >= 0", name="ck_commission_amount"),)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    referral_id: Mapped[str | None] = mapped_column(ForeignKey("referrals.id"), nullable=True)
    invoice_id: Mapped[str | None] = mapped_column(ForeignKey("invoices.id"), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    rule_description: Mapped[str] = mapped_column(Text, default="")
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payout_reference: Mapped[str | None] = mapped_column(String(200), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SubscriptionPlan(Record, Base):
    __tablename__ = "subscription_plans"
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500), default="")
    monthly_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    annual_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    employee_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ai_monthly_limit: Mapped[int] = mapped_column(Integer, default=1000)
    storage_limit_mb: Mapped[int] = mapped_column(Integer, default=1024)
    trial_days: Mapped[int] = mapped_column(Integer, default=30)
    features: Mapped[list] = mapped_column(JSON, default=list)
    entitlements: Mapped[list] = mapped_column(JSON, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    stripe_monthly_price_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    stripe_annual_price_id: Mapped[str | None] = mapped_column(String(100), nullable=True)


class SubscriptionPrice(Record, Base):
    __tablename__ = "subscription_prices"
    provider_price_id: Mapped[str] = mapped_column(String(100), unique=True)
    plan_slug: Mapped[str] = mapped_column(String(80), index=True)
    interval: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3))


class Subscription(Record, Base):
    __tablename__ = "subscriptions"
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id"), unique=True, index=True
    )
    plan_slug: Mapped[str] = mapped_column(String(80), default="professional")
    provider: Mapped[str] = mapped_column(String(32), default="manual")
    external_customer_id: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    external_subscription_id: Mapped[str | None] = mapped_column(
        String(200), nullable=True, unique=True
    )
    status: Mapped[str] = mapped_column(String(32), default="trialing", index=True)
    interval: Mapped[str] = mapped_column(String(20), default="monthly")
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    unit_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))
    current_period_start: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    current_period_end: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False)
    last_provider_event_at: Mapped[int] = mapped_column(Integer, default=0)


class BillingCheckout(Record, Base):
    __tablename__ = "billing_checkouts"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    provider: Mapped[str] = mapped_column(String(32))
    plan_slug: Mapped[str] = mapped_column(String(80))
    interval: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3))
    reference: Mapped[str] = mapped_column(String(200), unique=True)
    provider_id: Mapped[str | None] = mapped_column(String(200), nullable=True, unique=True)
    status: Mapped[str] = mapped_column(String(32), default="pending")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    checkout_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PaymentEvent(Record, Base):
    __tablename__ = "payment_events"
    __table_args__ = (
        UniqueConstraint("provider", "event_id", name="uq_payment_event_provider_id"),
    )
    provider: Mapped[str] = mapped_column(String(32))
    event_id: Mapped[str] = mapped_column(String(200))
    event_type: Mapped[str] = mapped_column(String(100))
    organization_id: Mapped[str | None] = mapped_column(
        ForeignKey("organizations.id"), nullable=True, index=True
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    outcome: Mapped[str] = mapped_column(String(100), default="processed")


class BillingTransaction(Record, Base):
    __tablename__ = "billing_transactions"
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    provider: Mapped[str] = mapped_column(String(32))
    provider_reference: Mapped[str] = mapped_column(String(200), unique=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(32), default="paid")
    receipt_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    refunded_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=Decimal("0"))


class PlatformContent(Record, Base):
    __tablename__ = "platform_content"
    kind: Mapped[str] = mapped_column(String(40), default="announcement")
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


DEFAULT_PLANS = [
    dict(
        slug="individual",
        name="Individual",
        description="For independent professionals.",
        monthly_price="5",
        annual_price="60",
        employee_limit=1,
        ai_monthly_limit=50,
        entitlements=["customers", "projects", "tasks", "reports", "documents", "ai"],
        features=[
            "Personal workspace",
            "Customer management",
            "Projects and tasks",
            "Basic reports",
        ],
    ),
    dict(
        slug="starter",
        name="Starter",
        description="For small service businesses.",
        monthly_price="15",
        annual_price="180",
        employee_limit=5,
        ai_monthly_limit=150,
        entitlements=[
            "customers",
            "projects",
            "tasks",
            "reports",
            "documents",
            "ai",
            "services",
            "finance",
        ],
        features=[
            "One organization",
            "5 employees",
            "CRM and projects",
            "Service requests",
            "Financial management",
        ],
    ),
    dict(
        slug="professional",
        name="Professional",
        description="For growing companies.",
        monthly_price="39",
        annual_price="468",
        employee_limit=20,
        ai_monthly_limit=1000,
        entitlements=[
            "customers",
            "projects",
            "tasks",
            "reports",
            "documents",
            "ai",
            "services",
            "finance",
            "agents",
            "news",
            "automations",
        ],
        features=[
            "20 employees",
            "Departments and custom roles",
            "Agent management",
            "Advanced reports",
            "AI assistant",
        ],
    ),
    dict(
        slug="business",
        name="Business",
        description="For larger organizations.",
        monthly_price="99",
        annual_price="1188",
        employee_limit=50,
        ai_monthly_limit=5000,
        entitlements=[
            "customers",
            "projects",
            "tasks",
            "reports",
            "documents",
            "ai",
            "services",
            "finance",
            "agents",
            "news",
            "automations",
        ],
        features=[
            "50 employees",
            "Advanced permissions",
            "Extended AI usage",
            "Priority support",
            "Advanced integrations",
        ],
    ),
    dict(
        slug="enterprise",
        name="Enterprise",
        description="Capacity and service agreement configured for your organization.",
        monthly_price=None,
        annual_price=None,
        employee_limit=None,
        ai_monthly_limit=10000,
        entitlements=[
            "customers",
            "projects",
            "tasks",
            "reports",
            "documents",
            "ai",
            "services",
            "finance",
            "agents",
            "news",
            "automations",
        ],
        features=[
            "Custom user capacity",
            "Custom integrations",
            "Dedicated onboarding",
            "Contracted service levels",
        ],
    ),
]


def seed_plans(db):
    from sqlalchemy import select

    for i, values in enumerate(DEFAULT_PLANS):
        if not db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.slug == values["slug"])):
            db.add(SubscriptionPlan(**values, sort_order=i))
    db.flush()
