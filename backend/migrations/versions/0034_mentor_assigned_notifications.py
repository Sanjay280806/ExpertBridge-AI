"""Notifications when an administrator assigns a mentor (slice 6.3)

Only widens the list of notification types. No table or row changes.

Revision ID: 0034
Revises: 0033
"""

from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None

# Every type up to slice 6.2 (migration 0033).
_OLD = (
    "'ticket_assigned', 'ticket_urgent', 'ticket_reply', 'ticket_information_requested', "
    "'ticket_status_changed', 'ticket_resolved', 'ticket_reopened', 'article_submitted', "
    "'article_reviewed', 'article_assigned', 'article_flagged', 'answer_reviewed', "
    "'learning_assigned', 'mentor_request_received', 'mentor_request_accepted', "
    "'mentor_request_declined', 'password_reset_requested', 'password_changed'"
)
_NEW = _OLD + ", 'mentor_assigned', 'mentee_assigned'"


def _notification_types(types: str) -> None:
    """Both columns that hold a notification type, as in migrations 0029, 0031 and 0033."""
    for table, column in (
        ("notifications", "type"),
        ("notification_preferences", "preference_key"),
    ):
        name = op.f(f"ck_{table}_{column}_valid")
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, f"{column} IN ({types})")


def upgrade() -> None:
    _notification_types(_NEW)


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE type IN ('mentor_assigned', 'mentee_assigned')")
    op.execute(
        "DELETE FROM notification_preferences "
        "WHERE preference_key IN ('mentor_assigned', 'mentee_assigned')"
    )
    _notification_types(_OLD)
