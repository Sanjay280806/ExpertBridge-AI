"""Home page data. Everything is read through the same access rules as the full pages.

The number of queries is fixed: it never grows with the number of tickets or messages.
"""

from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session, aliased, joinedload

from app.core.permissions import Permission
from app.models import AIAnswerReview, KnowledgeSource, Ticket, TicketMessage, User
from app.schemas import (
    AnnouncementOut,
    ArticleListItem,
    DashboardOut,
    JuniorPanel,
    KnowledgePanel,
    KnowledgeSourceOut,
    MentorFeedbackOut,
    MentorPanel,
    NotificationOut,
    NotificationPanel,
    PageOf,
    Person,
    RatingTotals,
    ReviewerPanel,
    TicketCounts,
    TicketSummary,
)
from app.services import (
    announcements,
    article_lists,
    article_quality,
    articles,
    conversations,
    feedback,
    mentoring,
    notifications,
    onboarding,
)
from app.services.auth import CurrentUser
from app.services.excerpts import plain_excerpt
from app.services.learning import present as learning
from app.services.rag.retrieval import usable_sources
from app.services.tickets import reviews
from app.services.tickets import service as tickets

_PANEL_SIZE = 5


def build(db: Session, current: CurrentUser) -> DashboardOut:
    recent, _ = conversations.list_owned(db, current, _PANEL_SIZE, 0)
    own, own_total = tickets.list_tickets(db, current, "mine", _PANEL_SIZE, 0, unfinished=True)
    latest, _ = notifications.list_own(db, current, _PANEL_SIZE)
    return DashboardOut(
        announcements=[AnnouncementOut.of(item) for item in announcements.current(db)],
        employee=JuniorPanel(
            recent_conversations=conversations.summaries(db, recent),
            open_tickets=PageOf(
                items=[TicketSummary.model_validate(t) for t in own], total=own_total
            ),
            recent_mentor_feedback=_mentor_feedback(db, current),
            notifications=NotificationPanel(
                unread=notifications.unread_count(db, current),
                latest=[NotificationOut.model_validate(item) for item in latest],
            ),
            learning_recommendations=learning.recommendations(db, current)[:3],
            **_learning(db, current),
            **_mentor_of(db, current),
        ),
        mentor=_mentor(db, current) if current.can(Permission.WORK_TICKETS) else None,
        reviewer=_reviewer(db, current) if current.can(Permission.REVIEW_ARTICLES) else None,
        knowledge=_knowledge(db) if current.can(Permission.MANAGE_KNOWLEDGE) else None,
    )


def _learning(db: Session, current: CurrentUser) -> dict:
    """Modules assigned to the user (unfinished first), and their own counts (slice 5.6)."""
    assigned = learning.mine(db, current)
    unfinished = [
        item
        for item in assigned
        if not (item.module.enrollment and item.module.enrollment.status == "completed")
    ]
    return {
        "learning_assignments": unfinished[:3],
        "learning_counts": learning.counts(db, current, len(unfinished)),
    }


def _mentor_of(db: Session, current: CurrentUser) -> dict:
    """Your mentor and your open request to become someone's mentee (slice 5.8)."""
    found = onboarding.mentor_of(db, current.id)
    pending = mentoring.pending_of(db, current)
    return {
        "my_mentor": mentoring.profile_out(*found) if found else None,
        "mentor_request": mentoring.request_out(pending) if pending else None,
    }


def _mentor_feedback(db: Session, current: CurrentUser) -> list[MentorFeedbackOut]:
    """The newest things mentors did on the user's own tickets: replies, resolutions and reviews.

    The newest five of each kind are enough to find the newest five of all. Internal notes are left
    out in the query itself, as everywhere (slice 3.6).
    """
    own = Ticket.created_by_user_id == current.id
    replies = db.execute(
        select(TicketMessage, Ticket)
        .join(Ticket, Ticket.id == TicketMessage.ticket_id)
        .where(
            own,
            TicketMessage.visibility == "public",
            TicketMessage.sender_user_id != Ticket.created_by_user_id,
        )
        .options(joinedload(TicketMessage.sender))
        .order_by(TicketMessage.created_at.desc(), TicketMessage.id)
        .limit(_PANEL_SIZE)
    )
    # Reopening clears `resolved_at`, so a resolution that did not hold is not shown. Only the
    # assigned mentor resolves a ticket, and it cannot be passed on after that.
    resolutions = db.execute(
        select(Ticket, User)
        .join(User, User.id == Ticket.assigned_to_user_id)
        .where(own, Ticket.resolved_at.is_not(None), Ticket.resolution_summary.is_not(None))
        .order_by(Ticket.resolved_at.desc(), Ticket.id)
        .limit(_PANEL_SIZE)
    )
    # Only the latest review of an answer counts, as on the ticket page and in the chat.
    newer = aliased(AIAnswerReview)
    is_replaced = (
        select(newer.id)
        .where(
            newer.ticket_id == AIAnswerReview.ticket_id,
            newer.message_id == AIAnswerReview.message_id,
            tuple_(newer.created_at, newer.id)
            > tuple_(AIAnswerReview.created_at, AIAnswerReview.id),
        )
        .exists()
    )
    reviewed = db.execute(
        select(AIAnswerReview, Ticket)
        .join(Ticket, Ticket.id == AIAnswerReview.ticket_id)
        .where(own, ~is_replaced)
        .options(joinedload(AIAnswerReview.reviewer))
        .order_by(AIAnswerReview.created_at.desc(), AIAnswerReview.id.desc())
        .limit(_PANEL_SIZE)
    )

    def item(ticket: Ticket, mentor: User, text: str, **fields) -> MentorFeedbackOut:
        return MentorFeedbackOut(
            ticket_id=ticket.id,
            ticket_number=ticket.ticket_number,
            ticket_title=ticket.title,
            mentor=Person.model_validate(mentor),
            excerpt=plain_excerpt(text),
            **fields,
        )

    found = [
        item(ticket, reply.sender, reply.body, kind="reply", created_at=reply.created_at)
        for reply, ticket in replies
    ]
    found += [
        item(
            ticket,
            mentor,
            ticket.resolution_summary,
            kind="resolution",
            created_at=ticket.resolved_at,
        )
        for ticket, mentor in resolutions
    ]
    found += [
        item(
            ticket,
            review.reviewer,
            # Empty for a correct answer without a comment: the verdict says it all.
            review.corrected_answer or review.explanation,
            kind="review",
            verdict=review.verdict,
            label=reviews.label_of(review),
            created_at=review.created_at,
        )
        for review, ticket in reviewed
    ]
    return sorted(found, key=lambda entry: entry.created_at, reverse=True)[:_PANEL_SIZE]


def _mentor(db: Session, current: CurrentUser) -> MentorPanel:
    def panel(view: tickets.View, *statuses: str) -> PageOf[TicketSummary]:
        items, total = tickets.list_tickets(
            db, current, view, _PANEL_SIZE, 0, unfinished=True, filters=tickets.Filters(statuses)
        )
        return PageOf(items=[TicketSummary.model_validate(t) for t in items], total=total)

    own_counts = TicketCounts.of(*tickets.counts(db, current, "assigned"))
    return MentorPanel(
        unassigned=panel("unassigned"),
        assigned=panel("assigned"),
        awaiting_acceptance=panel("assigned", "assigned"),
        waiting_for_employee=own_counts.by_status.get("waiting_for_employee", 0),
        queue_counts=TicketCounts.of(*tickets.counts(db, current, "unassigned")),
        own_counts=own_counts,
    )


def _reviewer(db: Session, current: CurrentUser) -> ReviewerPanel:
    waiting, total = article_lists.find(
        db, current, "review", article_lists.Filters(), _PANEL_SIZE, 0
    )
    return ReviewerPanel(
        ratings=RatingTotals(**feedback.rating_totals(db)),
        awaiting_review=PageOf(
            items=[
                ArticleListItem.build(
                    article, can_review=articles.can_review(current, article), open_flags=None
                )
                for article in waiting
            ],
            total=total,
        ),
        reported_articles=article_quality.flagged_total(db),
    )


def _knowledge(db: Session) -> KnowledgePanel:
    def count(*rules) -> int:
        return db.scalar(select(func.count()).select_from(KnowledgeSource).where(*rules)) or 0

    is_waiting = (KnowledgeSource.status == "indexed", KnowledgeSource.approval_status == "pending")
    waiting = db.scalars(
        select(KnowledgeSource)
        .where(*is_waiting)
        .options(joinedload(KnowledgeSource.owner))
        .order_by(KnowledgeSource.uploaded_at)
        .limit(_PANEL_SIZE)
    )
    return KnowledgePanel(
        in_use=count(usable_sources()),
        awaiting_approval=PageOf(
            items=[KnowledgeSourceOut.of(source) for source in waiting], total=count(*is_waiting)
        ),
        failed=count(KnowledgeSource.status == "failed"),
    )
