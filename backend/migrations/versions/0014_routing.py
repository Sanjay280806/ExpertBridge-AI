"""Rule-based routing: why the ticket went to its mentor (slice 3.4)

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tickets", sa.Column("routing_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("tickets", "routing_reason")
