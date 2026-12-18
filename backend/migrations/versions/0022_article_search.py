"""Full-text search over articles (slice 4.5)

Revision ID: 0022
Revises: 0021
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Filled by PostgreSQL for existing and new articles alike.
    op.add_column(
        "knowledge_articles",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(
                "setweight(to_tsvector('english', title), 'A') || "
                "setweight(to_tsvector('english', summary), 'B') || "
                "setweight(to_tsvector('english', body_markdown), 'C')",
                persisted=True,
            ),
            nullable=True,
        ),
    )
    op.create_index(
        op.f("ix_knowledge_articles_search_vector"),
        "knowledge_articles",
        ["search_vector"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_knowledge_articles_search_vector"), table_name="knowledge_articles")
    op.drop_column("knowledge_articles", "search_vector")
