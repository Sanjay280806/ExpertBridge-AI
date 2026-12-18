"""Articles written from tickets, searched together with documents (slice 4.1)

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_articles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("body_markdown", sa.Text(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=True),
        sa.Column("author_user_id", sa.Uuid(), nullable=False),
        sa.Column("source_ticket_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column(
            "access_scope", sa.String(length=20), server_default="organisation", nullable=False
        ),
        sa.Column("current_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("index_status", sa.String(length=20), server_default="none", nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'pending_review', 'approved', 'rejected', 'archived')",
            name=op.f("ck_knowledge_articles_status_valid"),
        ),
        sa.CheckConstraint(
            "access_scope IN ('organisation', 'team', 'restricted')",
            name=op.f("ck_knowledge_articles_access_scope_valid"),
        ),
        sa.CheckConstraint(
            "index_status IN ('none', 'pending', 'indexed', 'failed')",
            name=op.f("ck_knowledge_articles_index_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name=op.f("fk_knowledge_articles_category_id_categories"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["author_user_id"],
            ["users.id"],
            name=op.f("fk_knowledge_articles_author_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_ticket_id"],
            ["tickets.id"],
            name=op.f("fk_knowledge_articles_source_ticket_id_tickets"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["users.id"],
            name=op.f("fk_knowledge_articles_approved_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_articles")),
        sa.UniqueConstraint(
            "source_ticket_id", name=op.f("uq_knowledge_articles_source_ticket_id")
        ),
    )
    op.create_index(
        op.f("ix_knowledge_articles_status_updated_at"),
        "knowledge_articles",
        ["status", "updated_at"],
    )
    op.create_index(
        op.f("ix_knowledge_articles_author_user_id_updated_at"),
        "knowledge_articles",
        ["author_user_id", "updated_at"],
    )
    op.create_index(
        op.f("ix_knowledge_articles_category_id"), "knowledge_articles", ["category_id"]
    )

    op.create_table(
        "knowledge_article_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("article_id", sa.Uuid(), nullable=False),
        sa.Column("article_version", sa.Integer(), nullable=False),
        sa.Column("reviewer_user_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.String(length=20), nullable=False),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "decision IN ('approved', 'rejected', 'changes_requested')",
            name=op.f("ck_knowledge_article_reviews_decision_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["knowledge_articles.id"],
            name=op.f("fk_knowledge_article_reviews_article_id_knowledge_articles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_user_id"],
            ["users.id"],
            name=op.f("fk_knowledge_article_reviews_reviewer_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_article_reviews")),
    )
    op.create_index(
        op.f("ix_knowledge_article_reviews_article_id_created_at"),
        "knowledge_article_reviews",
        ["article_id", "created_at"],
    )

    # A passage now belongs to a document or to an article (D9). Existing ones keep their document.
    op.add_column("knowledge_chunks", sa.Column("knowledge_article_id", sa.Uuid(), nullable=True))
    op.add_column("knowledge_chunks", sa.Column("article_version", sa.Integer(), nullable=True))
    op.alter_column("knowledge_chunks", "knowledge_source_id", nullable=True)
    op.create_foreign_key(
        op.f("fk_knowledge_chunks_knowledge_article_id_knowledge_articles"),
        "knowledge_chunks",
        "knowledge_articles",
        ["knowledge_article_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint(
        op.f("uq_knowledge_chunks_knowledge_article_id_chunk_index"),
        "knowledge_chunks",
        ["knowledge_article_id", "chunk_index"],
    )
    op.create_check_constraint(
        op.f("ck_knowledge_chunks_exactly_one_parent"),
        "knowledge_chunks",
        "num_nonnulls(knowledge_source_id, knowledge_article_id) = 1",
    )

    op.add_column("message_sources", sa.Column("knowledge_article_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_message_sources_knowledge_article_id_knowledge_articles"),
        "message_sources",
        "knowledge_articles",
        ["knowledge_article_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    # Citations keep their copied title and excerpt, as after a document is deleted.
    op.drop_constraint(
        op.f("fk_message_sources_knowledge_article_id_knowledge_articles"),
        "message_sources",
        type_="foreignkey",
    )
    op.drop_column("message_sources", "knowledge_article_id")

    # The older version has no place for the passages of articles.
    op.execute("DELETE FROM knowledge_chunks WHERE knowledge_source_id IS NULL")
    op.drop_constraint(
        op.f("ck_knowledge_chunks_exactly_one_parent"), "knowledge_chunks", type_="check"
    )
    op.drop_constraint(
        op.f("uq_knowledge_chunks_knowledge_article_id_chunk_index"),
        "knowledge_chunks",
        type_="unique",
    )
    op.drop_constraint(
        op.f("fk_knowledge_chunks_knowledge_article_id_knowledge_articles"),
        "knowledge_chunks",
        type_="foreignkey",
    )
    op.alter_column("knowledge_chunks", "knowledge_source_id", nullable=False)
    op.drop_column("knowledge_chunks", "article_version")
    op.drop_column("knowledge_chunks", "knowledge_article_id")

    op.drop_table("knowledge_article_reviews")
    op.drop_table("knowledge_articles")
