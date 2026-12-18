"""Requests for changes, and notifications about articles (slice 4.3)

Revision ID: 0020
Revises: 0019
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

_TICKETS = (
    "ticket_assigned",
    "ticket_urgent",
    "ticket_reply",
    "ticket_information_requested",
    "ticket_status_changed",
    "ticket_resolved",
    "ticket_reopened",
)
_ARTICLES = ("article_submitted", "article_reviewed", "article_assigned")
_COLUMNS = (("notifications", "type"), ("notification_preferences", "preference_key"))


def _allow(types: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{type_}'" for type_ in types)
    for table, column in _COLUMNS:
        name = op.f(f"ck_{table}_{column}_valid")
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, f"{column} IN ({allowed})")


def upgrade() -> None:
    op.add_column(
        "knowledge_articles",
        sa.Column("changes_requested", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    _allow((*_TICKETS, *_ARTICLES))


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE type LIKE 'article%'")
    op.execute("DELETE FROM notification_preferences WHERE preference_key LIKE 'article%'")
    _allow(_TICKETS)
    op.drop_column("knowledge_articles", "changes_requested")
