"""Add Google identity and email OTP support.

Revision ID: 0002_google_email_otp
Revises: 0001_users_auth_tokens
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_google_email_otp"
down_revision = "0001_users_auth_tokens"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("users", "password_hash", existing_type=sa.String(length=255), nullable=True)
    op.add_column("users", sa.Column("google_sub", sa.String(length=255), nullable=True))
    op.create_index("ix_users_google_sub", "users", ["google_sub"], unique=True)
    op.add_column("auth_tokens", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"))


def downgrade():
    op.drop_column("auth_tokens", "attempts")
    op.drop_index("ix_users_google_sub", table_name="users")
    op.drop_column("users", "google_sub")
    op.alter_column("users", "password_hash", existing_type=sa.String(length=255), nullable=False)
