"""Mentors' reviews of AI answers (slice 3.7)

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_answer_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=True),
        sa.Column("ticket_id", sa.Uuid(), nullable=False),
        sa.Column("reviewer_user_id", sa.Uuid(), nullable=False),
        sa.Column("verdict", sa.String(length=20), nullable=False),
        sa.Column("corrected_answer", sa.Text(), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("suitable_for_reuse", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "verdict IN ('correct', 'partially_correct', 'incorrect', 'insufficient', "
            "'not_applicable')",
            name=op.f("ck_ai_answer_reviews_verdict_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            name=op.f("fk_ai_answer_reviews_message_id_messages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_user_id"],
            ["users.id"],
            name=op.f("fk_ai_answer_reviews_reviewer_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ticket_id"],
            ["tickets.id"],
            name=op.f("fk_ai_answer_reviews_ticket_id_tickets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_answer_reviews")),
    )
    op.create_index(op.f("ix_ai_answer_reviews_message_id"), "ai_answer_reviews", ["message_id"])
    op.create_index(op.f("ix_ai_answer_reviews_ticket_id"), "ai_answer_reviews", ["ticket_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_ai_answer_reviews_ticket_id"), table_name="ai_answer_reviews")
    op.drop_index(op.f("ix_ai_answer_reviews_message_id"), table_name="ai_answer_reviews")
    op.drop_table("ai_answer_reviews")
