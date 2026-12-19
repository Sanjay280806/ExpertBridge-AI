"""Password reset links and their notifications (slice 6.2)

Adds one table and two notification types. Existing rows are not touched.

Revision ID: 0033
Revises: 0032
"""

import sqlalchemy as sa
from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None

# Every type up to slice 5.8 (migration 0031).
_OLD = (
    "'ticket_assigned', 'ticket_urgent', 'ticket_reply', 'ticket_information_requested', "
    "'ticket_status_changed', 'ticket_resolved', 'ticket_reopened', 'article_submitted', "
    "'article_reviewed', 'article_assigned', 'article_flagged', 'answer_reviewed', "
    "'learning_assigned', 'mentor_request_received', 'mentor_request_accepted', "
    "'mentor_request_declined'"
)
_NEW = _OLD + ", 'password_reset_requested', 'password_changed'"


def _notification_types(types: str) -> None:
    """Both columns that hold a notification type, as in migrations 0029 and 0031."""
    for table, column in (
        ("notifications", "type"),
        ("notification_preferences", "preference_key"),
    ):
        name = op.f(f"ck_{table}_{column}_valid")
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, f"{column} IN ({types})")


def upgrade() -> None:
    op.create_table(
        "password_resets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("issued_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["issued_by_user_id"],
            ["users.id"],
            name=op.f("fk_password_resets_issued_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_password_resets_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_password_resets")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_password_resets_token_hash")),
    )
    op.create_index(
        op.f("ix_password_resets_user_id"), "password_resets", ["user_id"], unique=False
    )
    _notification_types(_NEW)


def downgrade() -> None:
    op.execute(
        "DELETE FROM notifications WHERE type IN ('password_reset_requested', 'password_changed')"
    )
    op.execute(
        "DELETE FROM notification_preferences "
        "WHERE preference_key IN ('password_reset_requested', 'password_changed')"
    )
    _notification_types(_OLD)
    op.drop_index(op.f("ix_password_resets_user_id"), table_name="password_resets")
    op.drop_table("password_resets")
