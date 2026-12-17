"""Full-text search over document passages (slice 2.11)

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Filled by PostgreSQL for existing and new passages alike. The section name is included,
    # because an error code is often the heading of its section.
    op.add_column(
        "knowledge_chunks",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(
                "to_tsvector('simple', coalesce(page_or_section, '') || ' ' || content)",
                persisted=True,
            ),
            nullable=True,
        ),
    )
    op.create_index(
        op.f("ix_knowledge_chunks_search_vector"),
        "knowledge_chunks",
        ["search_vector"],
        postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_knowledge_chunks_search_vector"), table_name="knowledge_chunks")
    op.drop_column("knowledge_chunks", "search_vector")
