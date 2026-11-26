"""Persist pinned shares and offers removed in the editor."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stream_offer_preferences",
        sa.Column("stream_id", sa.BigInteger(), primary_key=True),
        sa.Column("offer_id", sa.BigInteger(), primary_key=True),
        sa.Column("pinned_share", sa.SmallInteger(), nullable=True),
        sa.Column("removed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.CheckConstraint("pinned_share BETWEEN 0 AND 100", name="ck_stream_offer_preferences_share"),
    )


def downgrade() -> None:
    op.drop_table("stream_offer_preferences")
