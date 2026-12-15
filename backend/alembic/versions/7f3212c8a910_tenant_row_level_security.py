"""Enforce tenant row-level security for non-owner runtime database roles.

Revision ID: 7f3212c8a910
Revises: e5c76e8f6e30

PostgreSQL only. Migrations/seed run as the schema owner; API requests run as
an unprivileged non-owner role. Authentication and platform billing metadata
remain explicitly application-scoped. Do not grant BYPASSRLS or table ownership
to the application role. PostgreSQL default-deny applies if no tenant is set.
"""

from alembic import op

revision = "7f3212c8a910"
down_revision = "e5c76e8f6e30"
branch_labels = None
depends_on = None

TENANT_TABLES = (
    "customers",
    "customer_contacts",
    "projects",
    "project_members",
    "tasks",
    "services",
    "service_requests",
    "milestones",
    "comments",
    "documents",
    "activity_logs",
    "invoices",
    "invoice_items",
    "invoice_sequences",
    "payments",
    "expenses",
    "quotations",
    "agents",
    "referrals",
    "commissions",
    "notifications",
    "notification_preferences",
    "push_subscriptions",
    "ai_usage",
    "saved_articles",
    "automation_rules",
)
POLICY = "organization_id = NULLIF(current_setting('app.organization_id', true), '')"


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in TENANT_TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(
            f'CREATE POLICY tenant_isolation ON "{table}" TO PUBLIC USING ({POLICY}) WITH CHECK ({POLICY})'
        )


def downgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in reversed(TENANT_TABLES):
        op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{table}"')
        op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')
