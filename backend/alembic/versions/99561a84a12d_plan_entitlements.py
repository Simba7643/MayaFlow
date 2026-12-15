"""Add configurable subscription module entitlements.

Revision ID: 99561a84a12d
Revises: 7f3212c8a910
"""

from alembic import op
import sqlalchemy as sa

revision = "99561a84a12d"
down_revision = "7f3212c8a910"
branch_labels = None
depends_on = None

CORE = ["customers", "projects", "tasks", "reports", "documents", "ai"]
DEFAULTS = {
    "individual": CORE,
    "starter": CORE + ["services", "finance"],
    "professional": CORE + ["services", "finance", "agents", "news", "automations"],
    "business": CORE + ["services", "finance", "agents", "news", "automations"],
    "enterprise": CORE + ["services", "finance", "agents", "news", "automations"],
}


def upgrade():
    op.add_column(
        "subscription_plans",
        sa.Column("entitlements", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
    )
    plans = sa.table(
        "subscription_plans", sa.column("slug", sa.String()), sa.column("entitlements", sa.JSON())
    )
    for slug, modules in DEFAULTS.items():
        op.execute(plans.update().where(plans.c.slug == slug).values(entitlements=modules))


def downgrade():
    with op.batch_alter_table("subscription_plans") as batch:
        batch.drop_column("entitlements")
