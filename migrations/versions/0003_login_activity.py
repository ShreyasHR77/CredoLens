"""Add login activity audit records.

Revision ID: 0003_login_activity
Revises: 0002_google_email_otp
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_login_activity"
down_revision = "0002_google_email_otp"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "login_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("method", sa.String(length=24), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_login_events_user_id", "login_events", ["user_id"])
    op.create_index("ix_login_events_occurred_at", "login_events", ["occurred_at"])


def downgrade():
    op.drop_index("ix_login_events_occurred_at", table_name="login_events")
    op.drop_index("ix_login_events_user_id", table_name="login_events")
    op.drop_table("login_events")
