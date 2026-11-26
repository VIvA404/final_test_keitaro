"""Track campaign creation requests and Keitaro IDs."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "campaign_creations",
        sa.Column("idempotency_key", sa.String(128), primary_key=True),
        sa.Column("request_payload", postgresql.JSONB(), nullable=False),
        sa.Column("alias", sa.String(64), nullable=False),
        sa.Column("campaign_id", sa.BigInteger(), nullable=True),
        sa.Column("result", postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("alias", name="uq_campaign_creations_alias"),
        sa.CheckConstraint("campaign_id > 0", name="ck_campaign_creations_positive_campaign_id"),
        sa.CheckConstraint(
            "result IS NULL OR campaign_id IS NOT NULL", name="ck_campaign_creations_result_has_campaign"
        ),
    )


def downgrade() -> None:
    op.drop_table("campaign_creations")
