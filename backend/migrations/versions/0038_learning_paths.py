"""Learning paths and prerequisites (slice 7.5)

Adds three empty tables. Existing rows are not changed.

Revision ID: 0038
Revises: 0037
"""

import sqlalchemy as sa
from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "module_prerequisites",
        sa.Column("module_id", sa.Uuid(), nullable=False),
        sa.Column("prerequisite_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "module_id <> prerequisite_id", name=op.f("ck_module_prerequisites_not_itself")
        ),
        sa.ForeignKeyConstraint(
            ["module_id"],
            ["learning_modules.id"],
            name=op.f("fk_module_prerequisites_module_id_learning_modules"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["prerequisite_id"],
            ["learning_modules.id"],
            name=op.f("fk_module_prerequisites_prerequisite_id_learning_modules"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "module_id", "prerequisite_id", name=op.f("pk_module_prerequisites")
        ),
    )
    op.create_index(
        op.f("ix_module_prerequisites_prerequisite_id"), "module_prerequisites", ["prerequisite_id"]
    )
    op.create_table(
        "learning_paths",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'published', 'archived')",
            name=op.f("ck_learning_paths_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_learning_paths_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_learning_paths")),
        sa.UniqueConstraint("title", name=op.f("uq_learning_paths_title")),
    )
    op.create_table(
        "learning_path_steps",
        sa.Column("path_id", sa.Uuid(), nullable=False),
        sa.Column("module_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["path_id"],
            ["learning_paths.id"],
            name=op.f("fk_learning_path_steps_path_id_learning_paths"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["module_id"],
            ["learning_modules.id"],
            name=op.f("fk_learning_path_steps_module_id_learning_modules"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("path_id", "module_id", name=op.f("pk_learning_path_steps")),
    )
    op.create_index(op.f("ix_learning_path_steps_module_id"), "learning_path_steps", ["module_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_learning_path_steps_module_id"), table_name="learning_path_steps")
    op.drop_table("learning_path_steps")
    op.drop_table("learning_paths")
    op.drop_index(
        op.f("ix_module_prerequisites_prerequisite_id"), table_name="module_prerequisites"
    )
    op.drop_table("module_prerequisites")
