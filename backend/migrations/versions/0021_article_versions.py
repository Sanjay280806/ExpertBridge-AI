"""Versions of articles (slice 4.4, decision D10)

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("knowledge_articles", sa.Column("revises_id", sa.Uuid(), nullable=True))
    op.add_column("knowledge_articles", sa.Column("change_summary", sa.Text(), nullable=True))
    op.add_column("knowledge_articles", sa.Column("changed_by_user_id", sa.Uuid(), nullable=True))
    # Who changed the existing ones is only in the audit log. Most often it was the author.
    op.execute("UPDATE knowledge_articles SET changed_by_user_id = author_user_id")
    op.alter_column("knowledge_articles", "changed_by_user_id", nullable=False)
    op.create_foreign_key(
        op.f("fk_knowledge_articles_revises_id_knowledge_articles"),
        "knowledge_articles",
        "knowledge_articles",
        ["revises_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        op.f("fk_knowledge_articles_changed_by_user_id_users"),
        "knowledge_articles",
        "users",
        ["changed_by_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        op.f("uq_knowledge_articles_revises_id"), "knowledge_articles", ["revises_id"]
    )
    op.create_check_constraint(
        op.f("ck_knowledge_articles_new_version_not_in_use"),
        "knowledge_articles",
        "revises_id IS NULL OR status IN ('draft', 'pending_review', 'rejected')",
    )

    op.create_table(
        "knowledge_article_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("article_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("body_markdown", sa.Text(), nullable=False),
        sa.Column("change_summary", sa.Text(), nullable=True),
        sa.Column("changed_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["knowledge_articles.id"],
            name=op.f("fk_knowledge_article_versions_article_id_knowledge_articles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["changed_by_user_id"],
            ["users.id"],
            name=op.f("fk_knowledge_article_versions_changed_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["users.id"],
            name=op.f("fk_knowledge_article_versions_approved_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_article_versions")),
        sa.UniqueConstraint(
            "article_id",
            "version_number",
            name=op.f("uq_knowledge_article_versions_article_id_version_number"),
        ),
    )
    op.execute(
        "INSERT INTO knowledge_article_versions (id, article_id, version_number, title, summary, "
        "body_markdown, changed_by_user_id, approved_by, created_at) "
        "SELECT gen_random_uuid(), id, current_version, title, summary, body_markdown, "
        "changed_by_user_id, approved_by, coalesce(published_at, updated_at) "
        "FROM knowledge_articles WHERE status = 'approved'"
    )


def downgrade() -> None:
    op.drop_table("knowledge_article_versions")
    # New versions that nobody approved yet. The approved text of their article stays.
    op.execute("DELETE FROM knowledge_articles WHERE revises_id IS NOT NULL")
    op.drop_constraint(
        op.f("ck_knowledge_articles_new_version_not_in_use"), "knowledge_articles", type_="check"
    )
    op.drop_constraint(
        op.f("uq_knowledge_articles_revises_id"), "knowledge_articles", type_="unique"
    )
    op.drop_constraint(
        op.f("fk_knowledge_articles_changed_by_user_id_users"),
        "knowledge_articles",
        type_="foreignkey",
    )
    op.drop_constraint(
        op.f("fk_knowledge_articles_revises_id_knowledge_articles"),
        "knowledge_articles",
        type_="foreignkey",
    )
    op.drop_column("knowledge_articles", "changed_by_user_id")
    op.drop_column("knowledge_articles", "change_summary")
    op.drop_column("knowledge_articles", "revises_id")
