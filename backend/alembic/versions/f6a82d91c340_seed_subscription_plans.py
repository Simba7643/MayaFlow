
"""Seed the five official MayaFlow subscription plans.

Revision ID: f6a82d91c340
Revises: c43b09e821f1
"""

from alembic import op
import sqlalchemy as sa
from uuid import uuid4
from datetime import datetime, timezone


revision = "f6a82d91c340"
down_revision = "c43b09e821f1"
branch_labels = None
depends_on = None


PLANS = [
    {
        "slug": "individual",
        "name": "Individual",
        "description": "For independent professionals.",
        "monthly_price": 5,
        "annual_price": 60,
        "employee_limit": 1,
        "ai_monthly_limit": 50,
        "entitlements": ["customers", "projects", "tasks", "reports", "documents", "ai"],
        "features": ["Personal workspace", "Customer management", "Projects and tasks", "Basic reports"],
    },
    {
        "slug": "starter",
        "name": "Starter",
        "description": "For small service businesses.",
        "monthly_price": 15,
        "annual_price": 180,
        "employee_limit": 5,
        "ai_monthly_limit": 150,
        "entitlements": ["customers", "projects", "tasks", "reports", "documents", "ai", "services", "finance"],
        "features": ["One organization", "5 employees", "CRM and projects", "Service requests", "Financial management"],
    },
    {
        "slug": "professional",
        "name": "Professional",
        "description": "For growing companies.",
        "monthly_price": 39,
        "annual_price": 468,
        "employee_limit": 20,
        "ai_monthly_limit": 1000,
        "entitlements": ["customers", "projects", "tasks", "reports", "documents", "ai", "services", "finance", "agents", "news", "automations"],
        "features": ["20 employees", "Departments and custom roles", "Agent management", "Advanced reports", "AI assistant"],
    },
    {
        "slug": "business",
        "name": "Business",
        "description": "For larger organizations.",
        "monthly_price": 99,
        "annual_price": 1188,
        "employee_limit": 50,
        "ai_monthly_limit": 5000,
        "entitlements": ["customers", "projects", "tasks", "reports", "documents", "ai", "services", "finance", "agents", "news", "automations"],
        "features": ["50 employees", "Advanced permissions", "Extended AI usage", "Priority support", "Advanced integrations"],
    },
    {
        "slug": "enterprise",
        "name": "Enterprise",
        "description": "Capacity and service agreement configured for your organization.",
        "monthly_price": None,
        "annual_price": None,
        "employee_limit": None,
        "ai_monthly_limit": 10000,
        "entitlements": ["customers", "projects", "tasks", "reports", "documents", "ai", "services", "finance", "agents", "news", "automations"],
        "features": ["Custom user capacity", "Custom integrations", "Dedicated onboarding", "Contracted service levels"],
    },
]


def upgrade():
    plans = sa.table(
        "subscription_plans",
        sa.column("id", sa.String(36)),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
        sa.column("slug", sa.String(80)),
        sa.column("name", sa.String(100)),
        sa.column("description", sa.String(500)),
        sa.column("monthly_price", sa.Numeric(18, 2)),
        sa.column("annual_price", sa.Numeric(18, 2)),
        sa.column("currency", sa.String(3)),
        sa.column("employee_limit", sa.Integer()),
        sa.column("ai_monthly_limit", sa.Integer()),
        sa.column("storage_limit_mb", sa.Integer()),
        sa.column("trial_days", sa.Integer()),
        sa.column("features", sa.JSON()),
        sa.column("entitlements", sa.JSON()),
        sa.column("is_active", sa.Boolean()),
        sa.column("sort_order", sa.Integer()),
    )

    connection = op.get_bind()

    for index, plan in enumerate(PLANS):
        exists = connection.execute(
            sa.select(plans.c.slug).where(plans.c.slug == plan["slug"])
        ).first()

        if exists:
            continue

        now = datetime.now(timezone.utc)

        connection.execute(
            plans.insert().values(
                id=str(uuid4()),
                created_at=now,
                updated_at=now,
                slug=plan["slug"],
                name=plan["name"],
                description=plan["description"],
                monthly_price=plan["monthly_price"],
                annual_price=plan["annual_price"],
                currency="USD",
                employee_limit=plan["employee_limit"],
                ai_monthly_limit=plan["ai_monthly_limit"],
                storage_limit_mb=1024,
                trial_days=30,
                features=plan["features"],
                entitlements=plan["entitlements"],
                is_active=True,
                sort_order=index,
            )
        )


def downgrade():
    # Preserve subscription plans and any records that may depend on them.
    pass
