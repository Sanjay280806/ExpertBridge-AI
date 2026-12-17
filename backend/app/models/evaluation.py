from sqlalchemy import Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created, one_of, uuid_pk


class EvaluationRun(Base):
    """The result of one run of `python -m app.evaluation` (slice 2.1).

    Holds measures and question IDs only, never answer text, so a run can be shown to admins.
    """

    __tablename__ = "evaluation_runs"
    __table_args__ = (one_of("kind", ("search", "answers")), Index(None, "created_at"))

    id: Mapped[uuid_pk]
    kind: Mapped[str] = mapped_column(String(20))
    search_model: Mapped[str] = mapped_column(String(200))
    answer_provider: Mapped[str | None] = mapped_column(String(50))
    answer_model: Mapped[str | None] = mapped_column(String(200))
    prompt_version: Mapped[str | None] = mapped_column(String(50))
    min_relevance: Mapped[float]
    question_count: Mapped[int]
    summary_json: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    results_json: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    created_at: Mapped[created]
