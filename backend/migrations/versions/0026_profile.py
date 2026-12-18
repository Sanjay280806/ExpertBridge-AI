"""Profile: onboarding date and an uploaded picture (slice 5.2)

Revision ID: 0026
Revises: 0025
"""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("avatar_key", sa.String(length=300), nullable=True))
    op.add_column("users", sa.Column("onboarding_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "onboarding_date")
    op.drop_column("users", "avatar_key")
