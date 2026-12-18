"""Rating and reporting AI answers (slice 2.9), mentors' reviews of AI answers shared on their
tickets (slice 3.7), and reviewers' reviews of reported answers (slice 4.7)."""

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
    ReportReviewIn,
)
from app.services import feedback
from app.services.auth import CurrentUser
from app.services.tickets import reviews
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
    """Reported answers, newest first: only the question and the answer, and nothing else from the
    conversation or about who reported it (D15)."""
    items, total = feedback.list_reports(db, page.limit, page.offset, status)
    latest = reviews.latest_by_report(db, [item.id for item in items])
    return PageOf(items=[ReportOut.of(item, latest.get(item.id)) for item in items], total=total)


@router.post("/reports/{report_id}/review")
def review_report(
    report_id: uuid.UUID, body: ReportReviewIn, db: Db, current: Reviewer
) -> ReportOut:
    """A reviewer's verdict on a reported answer. It closes the report, and the person who reported
    the answer sees the review under it. Each review is a new record and the latest counts."""
    return ReportOut.of(*feedback.review(db, current, report_id, body))
