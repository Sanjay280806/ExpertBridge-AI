"""Keep each quiz attempt's questions and answers for later review (slice 5.5)

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Earlier attempts keep `NULL`: their questions may have changed since, so they are not guessed.
    op.add_column(
        "quiz_attempts",
        sa.Column("review_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("quiz_attempts", "review_json")
