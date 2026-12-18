"""Ratings, reports and usage of articles, archive and restore (slice 4.6)

Revision ID: 0023
Revises: 0022
"""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

_TYPES = (
    "ticket_assigned",
    "ticket_urgent",
    "ticket_reply",
    "ticket_information_requested",
    "ticket_status_changed",
    "ticket_resolved",
    "ticket_reopened",
    "article_submitted",
    "article_reviewed",
    "article_assigned",
)
_DECISIONS = ("approved", "rejected", "changes_requested")


def _allow(table: str, column: str, values: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    name = op.f(f"ck_{table}_{column}_valid")
    op.drop_constraint(name, table, type_="check")
    op.create_check_constraint(name, table, f"{column} IN ({allowed})")


def _allow_types(types: tuple[str, ...]) -> None:
    _allow("notifications", "type", types)
    _allow("notification_preferences", "preference_key", types)


def _of_article(table: str) -> tuple[sa.Column, sa.ForeignKeyConstraint]:
    return (
        sa.Column("article_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["knowledge_articles.id"],
            name=op.f(f"fk_{table}_article_id_knowledge_articles"),
            ondelete="CASCADE",
        ),
    )


def _moment(name: str) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        "knowledge_article_feedback",
        sa.Column("id", sa.Uuid(), nullable=False),
        *_of_article("knowledge_article_feedback"),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("article_version", sa.Integer(), nullable=False),
        sa.Column("helpful", sa.Boolean(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        _moment("created_at"),
        _moment("updated_at"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_knowledge_article_feedback_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_article_feedback")),
        sa.UniqueConstraint(
            "article_id", "user_id", name=op.f("uq_knowledge_article_feedback_article_id_user_id")
        ),
    )

    op.create_table(
        "article_flags",
        sa.Column("id", sa.Uuid(), nullable=False),
        *_of_article("article_flags"),
        sa.Column("reporter_user_id", sa.Uuid(), nullable=True),
        sa.Column("article_version", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=20), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="open", nullable=False),
        sa.Column("closed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        _moment("created_at"),
        sa.CheckConstraint(
            "reason IN ('outdated', 'incorrect')", name=op.f("ck_article_flags_reason_valid")
        ),
        sa.CheckConstraint(
            "status IN ('open', 'closed')", name=op.f("ck_article_flags_status_valid")
        ),
        sa.ForeignKeyConstraint(
            ["reporter_user_id"],
            ["users.id"],
            name=op.f("fk_article_flags_reporter_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["closed_by_user_id"],
            ["users.id"],
            name=op.f("fk_article_flags_closed_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_article_flags")),
    )
    op.create_index(
        op.f("ix_article_flags_article_id_status"), "article_flags", ["article_id", "status"]
    )
    op.create_index(
        "uq_article_flags_open",
        "article_flags",
        ["article_id", "reporter_user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )

    op.create_table(
        "article_usage_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        *_of_article("article_usage_events"),
        sa.Column("kind", sa.String(length=20), nullable=False),
        _moment("created_at"),
        sa.CheckConstraint(
            "kind IN ('viewed', 'cited')", name=op.f("ck_article_usage_events_kind_valid")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_article_usage_events")),
    )
    op.create_index(
        op.f("ix_article_usage_events_article_id_kind_created_at"),
        "article_usage_events",
        ["article_id", "kind", "created_at"],
    )

    _allow("knowledge_article_reviews", "decision", (*_DECISIONS, "archived", "restored"))
    _allow_types((*_TYPES, "article_flagged"))


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE type = 'article_flagged'")
    op.execute("DELETE FROM notification_preferences WHERE preference_key = 'article_flagged'")
    _allow_types(_TYPES)
    op.execute("DELETE FROM knowledge_article_reviews WHERE decision IN ('archived', 'restored')")
    _allow("knowledge_article_reviews", "decision", _DECISIONS)
    op.drop_table("article_usage_events")
    op.drop_table("article_flags")
    op.drop_table("knowledge_article_feedback")
