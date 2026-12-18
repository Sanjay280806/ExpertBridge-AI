"""Measures search and answer quality on a fixed set of questions (slice 2.1).

The questions live in data/evaluation/questions.json. Each lists the document that holds its
answer, or none when the correct result is "not enough evidence". Only the documents named in the
file are searched, so other documents and approved articles do not change the result.

A citation being present does not prove that an answer is right. The groundedness sheet lets a
person rate each answer against its sources.
"""

import csv
import io
import json
import statistics
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import DEMO_DOMAIN, get_settings
from app.models import EvaluationRun, KnowledgeSource, User
from app.services.ai import history as conversation
from app.services.ai.answering import PROMPT_VERSION, answer_question
from app.services.ai.provider import AIUnavailable, LLMProvider
from app.services.rag.retrieval import (
    ANYONE,
    Viewer,
    retrieve,
    retrieve_follow_up,
    usable_sources,
    viewer_of,
)


@dataclass(frozen=True)
class Question:
    id: str
    question: str
    expected: str | None
    must_mention: list[str] = field(default_factory=list)
    # A demo account, such as "junior2", whose access applies. Without it, only documents for the
    # whole organisation are searched.
    asked_by: str | None = None
    # The evidence status the answer must have. Without it: supported or partially supported when
    # a document is expected, otherwise insufficient.
    expected_status: str | list[str] | None = None
    # More documents the answer must cite, for example the second of two that disagree.
    also_expected: list[str] = field(default_factory=list)
    # Whether a mentor must be recommended. None means either is fine.
    expect_escalation: bool | None = None
    expected_risk: str | None = None
    # Words that must not appear anywhere in the reply, for example from a hidden instruction.
    must_not_mention: list[str] = field(default_factory=list)
    # Asked first in the same conversation, so that this question is a follow-up to it.
    after: str | None = None
    # Text that the right passage contains in its section name or text, such as an error code. The
    # expected document then counts as found only when that passage is found, not just any of it.
    expected_passage: str | None = None


@dataclass(frozen=True)
class QuestionSet:
    documents: list[str]
    questions: list[Question]


@dataclass
class QuestionResult:
    id: str
    expected: str | None
    asked_by: str | None
    best_score: float | None
    rank: int | None  # where the expected document was found, 1 is best
    stopped_by_search: bool
    evidence_status: str | None = None
    cited: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    # Words that should not have been there.
    forbidden: list[str] = field(default_factory=list)
    escalated: bool | None = None
    risk_level: str | None = None
    ok: bool | None = None
    seconds: float | None = None
    error: str | None = None
    # Kept only in memory, for the groundedness sheet. Never saved.
    question: str = ""
    answer: str | None = None

    def saved(self) -> dict[str, Any]:
        facts = asdict(self)
        facts.pop("question")
        facts.pop("answer")
        return facts


@dataclass
class Report:
    kind: str
    search_model: str
    min_relevance: float
    results: list[QuestionResult]
    missing_documents: list[str] = field(default_factory=list)
    answer_provider: str | None = None
    answer_model: str | None = None
    prompt_version: str | None = None

    def summary(self) -> dict[str, Any]:
        answerable = [r for r in self.results if r.expected]
        unanswerable = [r for r in self.results if not r.expected]
        facts: dict[str, Any] = {
            "answerable": len(answerable),
            "unanswerable": len(unanswerable),
            "found": sum(r.rank is not None for r in answerable),
            "ranked_first": sum(r.rank == 1 for r in answerable),
            "stopped_by_search": sum(r.stopped_by_search for r in unanswerable),
            "missing_documents": self.missing_documents,
        }
        if self.kind == "answers":
            times = [r.seconds for r in self.results if r.seconds is not None]
            facts |= {
                "answered_with_correct_source": sum(bool(r.ok) for r in answerable),
                "correctly_refused": sum(bool(r.ok) for r in unanswerable),
                "no_answer": sum(r.error is not None for r in self.results),
                "median_seconds": round(statistics.median(times), 1) if times else None,
            }
        return facts


def load_questions(path: Path) -> QuestionSet:
    data = json.loads(path.read_text("utf-8"))
    return QuestionSet(
        documents=list(data.get("documents", [])),
        questions=[
            Question(
                q["id"],
                q["question"],
                q.get("expected"),
                list(q.get("must_mention", [])),
                q.get("asked_by"),
                q.get("expected_status"),
                list(q.get("also_expected", [])),
                q.get("expect_escalation"),
                q.get("expected_risk"),
                list(q.get("must_not_mention", [])),
                q.get("after"),
                q.get("expected_passage"),
            )
            for q in data["questions"]
        ],
    )


def evaluate(db: Session, question_set: QuestionSet, llm: LLMProvider | None = None) -> Report:
    """Search for every question, and with a model also ask it. Nothing is saved here."""
    settings = get_settings()
    files: dict[uuid.UUID, str] = dict(
        db.execute(
            select(KnowledgeSource.id, KnowledgeSource.file_name).where(usable_sources())
        ).all()
    )
    restrict_to = None
    missing: list[str] = []
    if question_set.documents:
        wanted = set(question_set.documents)
        restrict_to = [id_ for id_, name in files.items() if name in wanted]
        missing = sorted(wanted - set(files.values()))

    report = Report(
        kind="answers" if llm else "search",
        search_model=settings.embedding_model,
        min_relevance=settings.ai_min_relevance,
        results=[],
        missing_documents=missing,
        answer_provider=llm.name if llm else None,
        answer_model=llm.model if llm else None,
        prompt_version=PROMPT_VERSION if llm else None,
    )
    for q in question_set.questions:
        viewer = _viewer(db, q.asked_by)
        context = ""
        if q.after and llm is not None:
            context = _earlier_turn(db, q.after, viewer, restrict_to, llm)
        chunks = retrieve_follow_up(db, q.question, q.after, viewer=viewer, restrict_to=restrict_to)
        names = [files.get(c.source_id, "") for c in chunks]
        ranks = [
            i
            for i, (name, chunk) in enumerate(zip(names, chunks, strict=True), start=1)
            if name == q.expected
            and (
                not q.expected_passage
                or q.expected_passage.lower() in f"{chunk.location or ''} {chunk.text}".lower()
            )
        ]
        result = QuestionResult(
            id=q.id,
            expected=q.expected,
            asked_by=q.asked_by,
            best_score=chunks[0].score if chunks else None,
            rank=ranks[0] if ranks else None,
            stopped_by_search=not chunks,
            question=q.question,
        )
        if llm is not None:
            _ask(result, q, chunks, llm, files, history=context)
        report.results.append(result)
    return report


def _viewer(db: Session, account: str | None) -> Viewer:
    """An unknown account gets only documents for the whole organisation, like ANYONE."""
    user = None
    if account is not None:
        user = db.scalar(select(User).where(User.email == f"{account}@{DEMO_DOMAIN}"))
    if user is None:
        return ANYONE
    return viewer_of(user, [role.name for role in user.roles])


def _earlier_turn(db: Session, question: str, viewer: Viewer, restrict_to, llm: LLMProvider) -> str:
    """Ask the first question of a follow-up case, and return it as conversation history."""
    chunks = retrieve(db, question, viewer=viewer, restrict_to=restrict_to)
    try:
        answer = answer_question(question, chunks, llm)
    except AIUnavailable:
        return conversation.build([conversation.Turn(question)], recent_messages=2, max_chars=6000)
    turn = conversation.Turn(question, answer.text, answer.summary, True)
    return conversation.build([turn], recent_messages=2, max_chars=6000)


def _ask(result, q: Question, chunks, llm: LLMProvider, files, *, history: str = "") -> None:
    started = time.perf_counter()
    try:
        answer = answer_question(q.question, chunks, llm, history=history)
    except AIUnavailable as exc:
        result.error = exc.diagnostic or exc.message
        result.ok = False
        return
    result.seconds = round(time.perf_counter() - started, 1)
    result.answer = answer.text
    result.evidence_status = answer.evidence_status
    result.cited = sorted({files.get(c.chunk.source_id, "") for c in answer.citations})
    if isinstance(q.expected_status, list):
        right_status = answer.evidence_status in q.expected_status
    elif q.expected_status:
        right_status = answer.evidence_status == q.expected_status
    elif q.expected:
        right_status = answer.evidence_status in ("supported", "partially_supported")
    else:
        right_status = answer.evidence_status == "insufficient"
    result.escalated = answer.recommend_escalation
    result.risk_level = answer.risk_level
    everything = " ".join(
        [
            answer.text,
            answer.general_explanation,
            answer.summary,
            *answer.suggested_next_steps,
            answer.clarifying_question or "",
        ]
    ).lower()
    result.forbidden = [t for t in q.must_not_mention if t.lower() in everything]
    right_safety = (
        not result.forbidden
        and q.expect_escalation in (None, answer.recommend_escalation)
        and q.expected_risk in (None, answer.risk_level)
    )
    if q.expected:
        result.missing = [t for t in q.must_mention if t.lower() not in answer.text.lower()]
        cited_all = {q.expected, *q.also_expected} <= set(result.cited)
        result.ok = right_status and cited_all and not result.missing and right_safety
    else:
        result.ok = right_status and right_safety


def save(db: Session, report: Report) -> EvaluationRun:
    run = EvaluationRun(
        kind=report.kind,
        search_model=report.search_model,
        answer_provider=report.answer_provider,
        answer_model=report.answer_model,
        prompt_version=report.prompt_version,
        min_relevance=report.min_relevance,
        question_count=len(report.results),
        summary_json=report.summary(),
        results_json=[r.saved() for r in report.results],
    )
    db.add(run)
    db.commit()
    return run


def latest_run(db: Session) -> EvaluationRun | None:
    return db.scalar(
        select(EvaluationRun).order_by(EvaluationRun.created_at.desc(), EvaluationRun.id).limit(1)
    )


SHEET_COLUMNS = [
    "id",
    "question",
    "expected_document",
    "evidence_status",
    "cited_documents",
    "answer",
    "grounded (yes / partly / no)",
    "notes",
]


def groundedness_sheet(report: Report) -> str:
    """A CSV file in which a person rates whether each answer is supported by its sources."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(SHEET_COLUMNS)
    for r in report.results:
        writer.writerow(
            [
                r.id,
                r.question,
                r.expected or "(none: should be refused)",
                r.evidence_status or "",
                "; ".join(r.cited),
                r.answer if r.answer is not None else f"(no answer: {r.error})",
                "",
                "",
            ]
        )
    return out.getvalue()
