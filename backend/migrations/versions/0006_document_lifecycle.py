"""Categories, expiry, rejection and versions of company documents (slice 2.3)

Revision ID: 0006
Revises: 0005
"""

import uuid

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

# Spec section 6. Kept here as written, so that later changes to the app do not change history.
CATEGORIES = (
    "Development environment setup",
    "Git and version control",
    "Coding standards and code review",
    "Frontend development",
    "Backend development",
    "APIs and integrations",
    "Databases and SQL",
    "Testing and debugging",
    "CI/CD and deployment concepts",
    "Security best practices",
    "Logging and monitoring",
    "Internal tools and engineering processes",
    "Team onboarding and workflow",
)


def upgrade() -> None:
    categories = op.create_table(
        "categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["categories.id"],
            name=op.f("fk_categories_parent_id_categories"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categories")),
        sa.UniqueConstraint("name", name=op.f("uq_categories_name")),
    )
    op.bulk_insert(
        categories,
        [{"id": uuid.uuid4(), "name": name} for name in CATEGORIES],
    )

    op.add_column("knowledge_sources", sa.Column("review_note", sa.Text(), nullable=True))
    op.add_column("knowledge_sources", sa.Column("category_id", sa.Uuid(), nullable=True))
    op.add_column(
        "knowledge_sources", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("knowledge_sources", sa.Column("replaces_source_id", sa.Uuid(), nullable=True))
    op.add_column(
        "knowledge_sources", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_foreign_key(
        op.f("fk_knowledge_sources_category_id_categories"),
        "knowledge_sources",
        "categories",
        ["category_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        op.f("fk_knowledge_sources_replaces_source_id_knowledge_sources"),
        "knowledge_sources",
        "knowledge_sources",
        ["replaces_source_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_knowledge_sources_category_id"), "knowledge_sources", ["category_id"])
    op.create_index(
        op.f("ix_knowledge_sources_replaces_source_id"),
        "knowledge_sources",
        ["replaces_source_id"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_knowledge_sources_replaces_source_id"), table_name="knowledge_sources")
    op.drop_index(op.f("ix_knowledge_sources_category_id"), table_name="knowledge_sources")
    op.drop_constraint(
        op.f("fk_knowledge_sources_replaces_source_id_knowledge_sources"),
        "knowledge_sources",
        type_="foreignkey",
    )
    op.drop_constraint(
        op.f("fk_knowledge_sources_category_id_categories"), "knowledge_sources", type_="foreignkey"
    )
    for column in ("archived_at", "replaces_source_id", "expires_at", "category_id", "review_note"):
        op.drop_column("knowledge_sources", column)
    op.drop_table("categories")
