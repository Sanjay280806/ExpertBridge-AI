"""Rating and reporting AI answers, the reviewers' list of reported answers (slice 2.9), and
mentors' reviews of AI answers shared on their tickets (slice 3.7)."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends

from app.api.deps import Db, Paging, require
from app.core.permissions import Permission
from app.schemas import (
    AnswerReviewIn,
    AnswerReviewOut,
    FeedbackIn,
    FeedbackOut,
    OwnReportOut,
    PageOf,
    ReportIn,
    ReportOut,
)
from app.services import feedback
from app.services.auth import CurrentUser
from app.services.tickets import service as tickets

router = APIRouter(tags=["answers"])
Asker = Annotated[CurrentUser, Depends(require(Permission.USE_ASSISTANT))]
Reviewer = Annotated[CurrentUser, Depends(require(Permission.REVIEW_ANSWERS))]
Mentor = Annotated[CurrentUser, Depends(require(Permission.WORK_TICKETS))]


@router.post("/messages/{message_id}/feedback")
def rate_answer(message_id: uuid.UUID, body: FeedbackIn, db: Db, current: Asker) -> FeedbackOut:
    """Helpful or not helpful, by the person who asked. Rating again replaces the rating."""
    saved = feedback.rate(db, current, message_id, body.rating, body.reason)
    return FeedbackOut.model_validate(saved)


@router.post("/messages/{message_id}/report", status_code=201)
def report_answer(message_id: uuid.UUID, body: ReportIn, db: Db, current: Asker) -> OwnReportOut:
    """Report an answer as inaccurate, unsafe or outdated.

    The question and this answer are copied for reviewers. The rest of the conversation is not.
    """
    saved = feedback.report(db, current, message_id, body.reason, body.details)
    return OwnReportOut.model_validate(saved)


@router.post("/messages/{message_id}/review", status_code=201)
def review_answer(
    message_id: uuid.UUID, body: AnswerReviewIn, db: Db, current: Mentor
) -> AnswerReviewOut:
    """The verdict of the ticket's assigned mentor on an AI answer shared on that ticket.

    Each review is a new record and the latest counts. The AI answer itself is never changed.
    """
    return AnswerReviewOut.of(tickets.review_answer(db, current, message_id, body))


@router.get("/reports")
def list_reports(
    db: Db, current: Reviewer, page: Paging, status: Literal["open", "closed"] = "open"
) -> PageOf[ReportOut]:
    items, total = feedback.list_reports(db, page.limit, page.offset, status)
    return PageOf(
        items=[
            ReportOut(
                id=item.id,
                reason=item.reason,
                details=item.details,
                status=item.status,
                created_at=item.created_at,
                question=item.shared_json.get("question"),
                answer=item.shared_json.get("answer"),
            )
            for item in items
        ],
        total=total,
    )
