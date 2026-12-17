"""Rotating refresh tokens for sessions (slice 2.10)

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("user_sessions", sa.Column("refresh_token_hash", sa.String(length=64)))
    op.add_column("user_sessions", sa.Column("previous_refresh_hash", sa.String(length=64)))
    op.add_column("user_sessions", sa.Column("refreshed_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("user_sessions", "refreshed_at")
    op.drop_column("user_sessions", "previous_refresh_hash")
    op.drop_column("user_sessions", "refresh_token_hash")
