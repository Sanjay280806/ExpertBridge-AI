"""Email for selected notifications (slice 7.7)

Adds two empty columns. Notifications that already exist are never sent by email.

Revision ID: 0040
Revises: 0039
"""

import sqlalchemy as sa
from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("notifications", sa.Column("email_status", sa.String(length=10), nullable=True))
    op.create_check_constraint(
        op.f("ck_notifications_email_status_valid"),
        "notifications",
        "email_status IN ('pending', 'sent', 'failed')",
    )
    op.create_index(
        "ix_notifications_email_pending",
        "notifications",
        ["created_at"],
        postgresql_where=sa.text("email_status = 'pending'"),
    )
    op.add_column("notification_preferences", sa.Column("email", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("notification_preferences", "email")
    op.drop_index("ix_notifications_email_pending", table_name="notifications")
    op.drop_constraint(op.f("ck_notifications_email_status_valid"), "notifications", type_="check")
    op.drop_column("notifications", "email_status")
