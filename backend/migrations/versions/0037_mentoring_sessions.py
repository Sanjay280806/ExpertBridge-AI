"""Mentoring sessions and people's time zones (slice 7.1)

Adds one table, one empty column and five notification types. Existing rows are not changed.

Revision ID: 0037
Revises: 0036
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None

# Every type up to slice 6.5 (migration 0036).
_OLD = (
    "'ticket_assigned', 'ticket_urgent', 'ticket_reply', 'ticket_information_requested', "
    "'ticket_status_changed', 'ticket_resolved', 'ticket_reopened', 'article_submitted', "
    "'article_reviewed', 'article_assigned', 'article_flagged', 'answer_reviewed', "
    "'learning_assigned', 'mentor_request_received', 'mentor_request_accepted', "
    "'mentor_request_declined', 'password_reset_requested', 'password_changed', "
    "'mentor_assigned', 'mentee_assigned', 'announcement'"
)
_ADDED = (
    "'session_requested', 'session_proposed', 'session_confirmed', 'session_declined', "
    "'session_cancelled'"
)


def _notification_types(types: str) -> None:
    """Both columns that hold a notification type, as in migrations 0029 to 0036."""
    for table, column in (
        ("notifications", "type"),
        ("notification_preferences", "preference_key"),
    ):
        name = op.f(f"ck_{table}_{column}_valid")
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, f"{column} IN ({types})")


def upgrade() -> None:
    op.add_column("users", sa.Column("time_zone", sa.String(length=64), nullable=True))
    op.create_table(
        "mentoring_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("junior_user_id", sa.Uuid(), nullable=False),
        sa.Column("mentor_user_id", sa.Uuid(), nullable=False),
        sa.Column("ticket_id", sa.Uuid(), nullable=True),
        sa.Column("topic", sa.String(length=200), nullable=False),
        sa.Column("notes", sa.Text(), server_default="", nullable=False),
        sa.Column("slots_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("proposed_start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("proposed_end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="requested", nullable=False),
        sa.Column("meeting_location_or_link", sa.String(length=500), nullable=True),
        sa.Column("time_zone", sa.String(length=64), nullable=False),
        sa.Column("response_note", sa.Text(), nullable=True),
        sa.Column("cancelled_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('requested', 'proposed', 'confirmed', 'declined', 'cancelled')",
            name=op.f("ck_mentoring_sessions_status_valid"),
        ),
        sa.CheckConstraint(
            "proposed_end_at > proposed_start_at",
            name=op.f("ck_mentoring_sessions_ends_after_start"),
        ),
        sa.CheckConstraint(
            "junior_user_id <> mentor_user_id", name=op.f("ck_mentoring_sessions_two_people")
        ),
        sa.ForeignKeyConstraint(
            ["junior_user_id"],
            ["users.id"],
            name=op.f("fk_mentoring_sessions_junior_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["mentor_user_id"],
            ["users.id"],
            name=op.f("fk_mentoring_sessions_mentor_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name=op.f("fk_mentoring_sessions_ticket_id_tickets"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["cancelled_by_user_id"],
            ["users.id"],
            name=op.f("fk_mentoring_sessions_cancelled_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mentoring_sessions")),
    )
    for person in ("junior_user_id", "mentor_user_id"):
        op.create_index(
            op.f(f"ix_mentoring_sessions_{person}_proposed_end_at"),
            "mentoring_sessions",
            [person, "proposed_end_at"],
        )
    _notification_types(f"{_OLD}, {_ADDED}")


def downgrade() -> None:
    op.execute(f"DELETE FROM notifications WHERE type IN ({_ADDED})")  # noqa: S608 - a constant of this file
    op.execute(f"DELETE FROM notification_preferences WHERE preference_key IN ({_ADDED})")  # noqa: S608 - a constant of this file
    _notification_types(_OLD)
    for person in ("mentor_user_id", "junior_user_id"):
        op.drop_index(
            op.f(f"ix_mentoring_sessions_{person}_proposed_end_at"),
            table_name="mentoring_sessions",
        )
    op.drop_table("mentoring_sessions")
    op.drop_column("users", "time_zone")
