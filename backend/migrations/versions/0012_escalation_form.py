"""Full escalation form: category, tags, steps tried, preferences and mentor profiles (slice 3.2)

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def _created() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.add_column("tickets", sa.Column("category_id", sa.Uuid(), nullable=True))
    op.add_column("tickets", sa.Column("attempted_steps", sa.Text(), nullable=True))
    op.add_column("tickets", sa.Column("expected_outcome", sa.Text(), nullable=True))
    op.add_column("tickets", sa.Column("preferred_mentor_id", sa.Uuid(), nullable=True))
    op.add_column("tickets", sa.Column("preferred_team_id", sa.Uuid(), nullable=True))
    op.add_column("tickets", sa.Column("urgent_reason", sa.Text(), nullable=True))
    op.create_foreign_key(
        op.f("fk_tickets_category_id_categories"),
        "tickets",
        "categories",
        ["category_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        op.f("fk_tickets_preferred_mentor_id_users"),
        "tickets",
        "users",
        ["preferred_mentor_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        op.f("fk_tickets_preferred_team_id_teams"),
        "tickets",
        "teams",
        ["preferred_team_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "tags",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=30), nullable=False),
        _created(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tags")),
        sa.UniqueConstraint("name", name=op.f("uq_tags_name")),
    )
    op.create_table(
        "ticket_tags",
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("tag_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tag_id"], ["tags.id"], name=op.f("fk_ticket_tags_tag_id_tags"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name=op.f("fk_ticket_tags_ticket_id_tickets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("ticket_id", "tag_id", name=op.f("pk_ticket_tags")),
    )
    op.create_table(
        "mentor_profiles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("bio", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "expertise_tags",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "availability_status", sa.String(length=20), server_default="available", nullable=False
        ),
        sa.Column("working_hours_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("accepting_requests", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "availability_status IN ('available', 'busy', 'away')",
            name=op.f("ck_mentor_profiles_availability_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_mentor_profiles_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_mentor_profiles")),
    )


def downgrade() -> None:
    op.drop_table("mentor_profiles")
    op.drop_table("ticket_tags")
    op.drop_table("tags")
    op.drop_constraint(op.f("fk_tickets_preferred_team_id_teams"), "tickets", type_="foreignkey")
    op.drop_constraint(op.f("fk_tickets_preferred_mentor_id_users"), "tickets", type_="foreignkey")
    op.drop_constraint(op.f("fk_tickets_category_id_categories"), "tickets", type_="foreignkey")
    for column in (
        "urgent_reason",
        "preferred_team_id",
        "preferred_mentor_id",
        "expected_outcome",
        "attempted_steps",
        "category_id",
    ):
        op.drop_column("tickets", column)
