"""First response time on tickets (slice 3.5)

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tickets", sa.Column("first_response_at", sa.DateTime(timezone=True), nullable=True)
    )
    # Existing tickets: the first public reply from anyone but the employee who asked.
    op.execute(
        """
        UPDATE tickets SET first_response_at = first.created_at
        FROM (
            SELECT m.ticket_id, min(m.created_at) AS created_at
            FROM ticket_messages m JOIN tickets t ON t.id = m.ticket_id
            WHERE m.sender_user_id <> t.created_by_user_id AND m.visibility = 'public'
            GROUP BY m.ticket_id
        ) AS first
        WHERE tickets.id = first.ticket_id
        """
    )
    # Resolved without a reply: the resolution was the first response.
    op.execute(
        "UPDATE tickets SET first_response_at = resolved_at "
        "WHERE first_response_at IS NULL AND resolved_at IS NOT NULL"
    )
    op.create_index(op.f("ix_tickets_created_at"), "tickets", ["created_at"])


def downgrade() -> None:
    op.drop_index(op.f("ix_tickets_created_at"), table_name="tickets")
    op.drop_column("tickets", "first_response_at")
