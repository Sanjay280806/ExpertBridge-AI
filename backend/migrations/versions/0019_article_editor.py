"""Owner, tags, related documents and access of articles (slice 4.2)

Revision ID: 0019
Revises: 0018
"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

_GRANTEE = "uq_knowledge_access_grants_grantee"


def _link(name: str, column: str, target: str) -> None:
    """A table that connects articles with something else."""
    op.create_table(
        name,
        sa.Column("article_id", sa.Uuid(), nullable=False),
        sa.Column(column, sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["knowledge_articles.id"],
            name=op.f(f"fk_{name}_article_id_knowledge_articles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            [column],
            [f"{target}.id"],
            name=op.f(f"fk_{name}_{column}_{target}"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("article_id", column, name=op.f(f"pk_{name}")),
    )


def upgrade() -> None:
    _link("article_tags", "tag_id", "tags")
    _link("article_related_sources", "knowledge_source_id", "knowledge_sources")
    op.create_index(
        op.f("ix_article_related_sources_knowledge_source_id"),
        "article_related_sources",
        ["knowledge_source_id"],
    )
    _link("article_contributors", "user_id", "users")

    # Until now, the author was the only one who could change an article.
    op.add_column("knowledge_articles", sa.Column("owner_user_id", sa.Uuid(), nullable=True))
    op.execute("UPDATE knowledge_articles SET owner_user_id = author_user_id")
    op.alter_column("knowledge_articles", "owner_user_id", nullable=False)
    op.create_foreign_key(
        op.f("fk_knowledge_articles_owner_user_id_users"),
        "knowledge_articles",
        "users",
        ["owner_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        op.f("ix_knowledge_articles_owner_user_id_updated_at"),
        "knowledge_articles",
        ["owner_user_id", "updated_at"],
    )
    op.execute(
        "INSERT INTO article_contributors (article_id, user_id) "
        "SELECT id, author_user_id FROM knowledge_articles"
    )

    # A grant now belongs to a document or to an article (D8). Existing ones keep their document.
    op.add_column(
        "knowledge_access_grants", sa.Column("knowledge_article_id", sa.Uuid(), nullable=True)
    )
    op.alter_column("knowledge_access_grants", "knowledge_source_id", nullable=True)
    op.create_foreign_key(
        "fk_knowledge_access_grants_article",
        "knowledge_access_grants",
        "knowledge_articles",
        ["knowledge_article_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(
        op.f("ix_knowledge_access_grants_knowledge_article_id"),
        "knowledge_access_grants",
        ["knowledge_article_id"],
    )
    op.create_check_constraint(
        op.f("ck_knowledge_access_grants_exactly_one_parent"),
        "knowledge_access_grants",
        "num_nonnulls(knowledge_source_id, knowledge_article_id) = 1",
    )
    op.drop_constraint(_GRANTEE, "knowledge_access_grants", type_="unique")
    op.create_unique_constraint(
        _GRANTEE,
        "knowledge_access_grants",
        ["knowledge_source_id", "knowledge_article_id", "team_id", "role_id", "user_id"],
        postgresql_nulls_not_distinct=True,
    )


def downgrade() -> None:
    # A team or restricted article keeps its scope. Without grants, only its author and reviewers
    # can open it, so nobody gets access by going back.
    op.execute("DELETE FROM knowledge_access_grants WHERE knowledge_source_id IS NULL")
    op.drop_constraint(_GRANTEE, "knowledge_access_grants", type_="unique")
    op.create_unique_constraint(
        _GRANTEE,
        "knowledge_access_grants",
        ["knowledge_source_id", "team_id", "role_id", "user_id"],
        postgresql_nulls_not_distinct=True,
    )
    op.drop_constraint(
        op.f("ck_knowledge_access_grants_exactly_one_parent"),
        "knowledge_access_grants",
        type_="check",
    )
    op.drop_index(
        op.f("ix_knowledge_access_grants_knowledge_article_id"),
        table_name="knowledge_access_grants",
    )
    op.drop_constraint(
        "fk_knowledge_access_grants_article", "knowledge_access_grants", type_="foreignkey"
    )
    op.alter_column("knowledge_access_grants", "knowledge_source_id", nullable=False)
    op.drop_column("knowledge_access_grants", "knowledge_article_id")

    op.drop_index(
        op.f("ix_knowledge_articles_owner_user_id_updated_at"), table_name="knowledge_articles"
    )
    op.drop_constraint(
        op.f("fk_knowledge_articles_owner_user_id_users"), "knowledge_articles", type_="foreignkey"
    )
    op.drop_column("knowledge_articles", "owner_user_id")

    op.drop_table("article_contributors")
    op.drop_table("article_related_sources")
    op.drop_table("article_tags")
