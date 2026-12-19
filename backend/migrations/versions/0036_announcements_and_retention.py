"""Announcements (slice 6.5) and the retention job's mark on tickets (slice 6.7)

Adds the announcements table, the `announcement` notification type, and `tickets.anonymised_at`.
Nothing is changed in existing rows.

Revision ID: 0036
Revises: 0035
"""

import sqlalchemy as sa
from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None

# Every type up to slice 6.3 (migration 0034).
_OLD = (
    "'ticket_assigned', 'ticket_urgent', 'ticket_reply', 'ticket_information_requested', "
    "'ticket_status_changed', 'ticket_resolved', 'ticket_reopened', 'article_submitted', "
    "'article_reviewed', 'article_assigned', 'article_flagged', 'answer_reviewed', "
    "'learning_assigned', 'mentor_request_received', 'mentor_request_accepted', "
    "'mentor_request_declined', 'password_reset_requested', 'password_changed', "
    "'mentor_assigned', 'mentee_assigned'"
)
_NEW = _OLD + ", 'announcement'"


def _notification_types(types: str) -> None:
    """Both columns that hold a notification type, as in migrations 0029 to 0034."""
    for table, column in (
        ("notifications", "type"),
        ("notification_preferences", "preference_key"),
    ):
        name = op.f(f"ck_{table}_{column}_valid")
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, f"{column} IN ({types})")


def upgrade() -> None:
    op.create_table(
        "announcements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "ends_at IS NULL OR ends_at > starts_at",
            name=op.f("ck_announcements_ends_after_start"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_announcements_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_announcements")),
    )
    op.create_index(
        op.f("ix_announcements_starts_at_ends_at"), "announcements", ["starts_at", "ends_at"]
    )
    op.add_column("tickets", sa.Column("anonymised_at", sa.DateTime(timezone=True)))
    _notification_types(_NEW)


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE type = 'announcement'")
    op.execute("DELETE FROM notification_preferences WHERE preference_key = 'announcement'")
    _notification_types(_OLD)
    op.drop_column("tickets", "anonymised_at")
    op.drop_index(op.f("ix_announcements_starts_at_ends_at"), table_name="announcements")
    op.drop_table("announcements")
