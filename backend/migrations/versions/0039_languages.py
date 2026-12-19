"""The language of the interface and of AI answers (slice 7.6)

Adds two columns with defaults: an English interface, and answers in the question's language.

Revision ID: 0039
Revises: 0038
"""

import sqlalchemy as sa
from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("language", sa.String(length=10), server_default="en", nullable=False)
    )
    op.add_column(
        "users",
        sa.Column("answer_language", sa.String(length=10), server_default="auto", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "answer_language")
    op.drop_column("users", "language")
