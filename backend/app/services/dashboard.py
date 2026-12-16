"""Home page data. Everything is read through the same access rules as the full pages."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.permissions import Permission
from app.models import KnowledgeSource
from app.schemas import (
    ConversationOut,
    DashboardOut,
    JuniorPanel,
    KnowledgePanel,
    KnowledgeSourceOut,
    MentorPanel,
    PageOf,
    TicketSummary,
)
from app.services import conversations
from app.services.auth import CurrentUser
from app.services.rag.retrieval import usable_sources
from app.services.tickets import service as tickets

_PANEL_SIZE = 5


def build(db: Session, current: CurrentUser) -> DashboardOut:
    recent, _ = conversations.list_owned(db, current, _PANEL_SIZE, 0)
    own, own_total = tickets.list_tickets(db, current, "mine", _PANEL_SIZE, 0, unfinished=True)
    return DashboardOut(
        employee=JuniorPanel(
            recent_conversations=[ConversationOut.model_validate(c) for c in recent],
            open_tickets=PageOf(
                items=[TicketSummary.model_validate(t) for t in own], total=own_total
            ),
        ),
        mentor=_mentor(db, current) if current.can(Permission.WORK_TICKETS) else None,
        knowledge=_knowledge(db) if current.can(Permission.MANAGE_KNOWLEDGE) else None,
    )


def _mentor(db: Session, current: CurrentUser) -> MentorPanel:
    def panel(view: tickets.View) -> PageOf[TicketSummary]:
        items, total = tickets.list_tickets(db, current, view, _PANEL_SIZE, 0, unfinished=True)
        return PageOf(items=[TicketSummary.model_validate(t) for t in items], total=total)

    return MentorPanel(unassigned=panel("unassigned"), assigned=panel("assigned"))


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
