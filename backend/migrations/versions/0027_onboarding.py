"""First-login onboarding: interests, learning goals and mentor assignments (slice 5.3)

Revision ID: 0027
Revises: 0026
"""

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mentor_assignments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("junior_user_id", sa.Uuid(), nullable=False),
        sa.Column("mentor_user_id", sa.Uuid(), nullable=False),
        sa.Column("assigned_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "start_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.ForeignKeyConstraint(
            ["assigned_by_user_id"],
            ["users.id"],
            name=op.f("fk_mentor_assignments_assigned_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["junior_user_id"],
            ["users.id"],
            name=op.f("fk_mentor_assignments_junior_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["mentor_user_id"],
            ["users.id"],
            name=op.f("fk_mentor_assignments_mentor_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mentor_assignments")),
    )
    op.create_index(
        op.f("ix_mentor_assignments_mentor_user_id"),
        "mentor_assignments",
        ["mentor_user_id"],
        unique=False,
    )
    op.create_index(
        "uq_mentor_assignments_active_junior",
        "mentor_assignments",
        ["junior_user_id"],
        unique=True,
        postgresql_where=sa.text("active"),
    )
    op.create_table(
        "user_interests",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name=op.f("fk_user_interests_category_id_categories"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_interests_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "category_id", name=op.f("pk_user_interests")),
    )
    op.add_column(
        "user_skills",
        sa.Column(
            "is_learning_goal", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    # Accounts made before onboarding existed are already in use: they are not sent to the welcome
    # page. Nothing is deleted. The downgrade leaves the flag as it is.
    op.execute("UPDATE users SET onboarding_completed = true WHERE NOT onboarding_completed")


def downgrade() -> None:
    op.drop_column("user_skills", "is_learning_goal")
    op.drop_table("user_interests")
    op.drop_index(
        "uq_mentor_assignments_active_junior",
        table_name="mentor_assignments",
        postgresql_where=sa.text("active"),
    )
    op.drop_index(op.f("ix_mentor_assignments_mentor_user_id"), table_name="mentor_assignments")
    op.drop_table("mentor_assignments")
