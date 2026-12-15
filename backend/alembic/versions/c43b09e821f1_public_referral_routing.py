"""Add public code-to-tenant routing for consented referral registration.

Revision ID: c43b09e821f1
Revises: 99561a84a12d

This table intentionally has no tenant RLS; it contains routing IDs only.
The resolver establishes tenant scope and checks agent/org status before exposing
only the display names or accepting an explicitly consented referral.
"""

from alembic import op
import sqlalchemy as sa

revision = "c43b09e821f1"
down_revision = "99561a84a12d"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "public_referral_codes",
        sa.Column("code", sa.String(32), primary_key=True),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False
        ),
        sa.Column(
            "agent_id", sa.String(36), sa.ForeignKey("agents.id"), nullable=False, unique=True
        ),
    )
    op.create_index(
        "ix_public_referral_codes_organization_id", "public_referral_codes", ["organization_id"]
    )
    op.execute(
        "INSERT INTO public_referral_codes (code,organization_id,agent_id) SELECT referral_code,organization_id,id FROM agents"
    )


def downgrade():
    op.drop_index("ix_public_referral_codes_organization_id", table_name="public_referral_codes")
    op.drop_table("public_referral_codes")
