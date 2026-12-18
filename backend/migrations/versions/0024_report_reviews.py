"""Reviews of reported AI answers (slice 4.7)

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

_TABLE = "ai_answer_reviews"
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
    "article_flagged",
)


def _allow_types(types: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{value}'" for value in types)
    for table, column in (
        ("notifications", "type"),
        ("notification_preferences", "preference_key"),
    ):
        name = op.f(f"ck_{table}_{column}_valid")
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, f"{column} IN ({allowed})")


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("report_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_ai_answer_reviews_report_id_answer_reports"),
        _TABLE,
        "answer_reports",
        ["report_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(op.f("ix_ai_answer_reviews_report_id"), _TABLE, ["report_id"])
    op.alter_column(_TABLE, "ticket_id", nullable=True)
    op.create_check_constraint(
        op.f("ck_ai_answer_reviews_one_origin"), _TABLE, "num_nonnulls(ticket_id, report_id) = 1"
    )
    _allow_types((*_TYPES, "answer_reviewed"))


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE type = 'answer_reviewed'")
    op.execute("DELETE FROM notification_preferences WHERE preference_key = 'answer_reviewed'")
    _allow_types(_TYPES)
    # The older table has no place for these reviews, so their reports wait again.
    op.execute(
        "UPDATE answer_reports SET status = 'open' "
        "WHERE id IN (SELECT report_id FROM ai_answer_reviews)"
    )
    op.execute("DELETE FROM ai_answer_reviews WHERE ticket_id IS NULL")
    op.drop_constraint(op.f("ck_ai_answer_reviews_one_origin"), _TABLE, type_="check")
    op.alter_column(_TABLE, "ticket_id", nullable=False)
    op.drop_index(op.f("ix_ai_answer_reviews_report_id"), table_name=_TABLE)
    op.drop_constraint(
        op.f("fk_ai_answer_reviews_report_id_answer_reports"), _TABLE, type_="foreignkey"
    )
    op.drop_column(_TABLE, "report_id")
