"""Request and response shapes. These lists decide which fields ever leave the backend."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from app.models import KnowledgeSource, Message, Ticket, TicketMessage, User
from app.services.auth import CurrentUser, is_demo_account


def _without_nul(value: Any) -> Any:
    """PostgreSQL cannot store this character, which copied terminal output can contain."""
    return value.replace("\x00", "") if isinstance(value, str) else value


def _text(max_length: int, min_length: int = 1) -> Any:
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length),
        BeforeValidator(_without_nul),
    ]


class Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PageOf[T](BaseModel):
    items: list[T]
    total: int


# --- Identity ----------------------------------------------------------------------------------


class LoginIn(BaseModel):
    email: _text(320, 3)
    password: Annotated[str, Field(min_length=1, max_length=200)]


class Person(Schema):
    """The little that other users may see about someone."""

    id: uuid.UUID
    name: str
    job_title: str | None


class Me(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    job_title: str | None
    experience_level: str | None
    roles: list[str]
    permissions: list[str]
    is_demo: bool

    @classmethod
    def of(cls, current: CurrentUser) -> "Me":
        user: User = current.user
        return cls(
            id=user.id,
            name=user.name,
            email=user.email,
            job_title=user.job_title,
            experience_level=user.experience_level,
            roles=current.roles,
            permissions=sorted(current.permissions),
            is_demo=is_demo_account(user.email),
        )


# --- Knowledge ---------------------------------------------------------------------------------


class KnowledgeSourceOut(Schema):
    id: uuid.UUID
    title: str
    description: str
    file_name: str
    mime_type: str
    file_size: int
    status: str
    approval_status: str
    error_message: str | None
    uploaded_at: datetime
    processed_at: datetime | None
    approved_at: datetime | None
    owner: Person

    @classmethod
    def of(cls, source: KnowledgeSource) -> "KnowledgeSourceOut":
        return cls.model_validate(source)


# --- Conversations -----------------------------------------------------------------------------


class ConversationOut(Schema):
    id: uuid.UUID
    title: str
    status: str
    created_at: datetime
    updated_at: datetime


class AskIn(BaseModel):
    content: _text(4000)


class SourceOut(Schema):
    citation_number: int
    source_title: str
    page_or_section: str | None
    excerpt: str


class MessageOut(BaseModel):
    id: uuid.UUID
    sender_type: str
    content: str
    content_format: str
    created_at: datetime
    evidence_status: str | None
    model_asked: bool
    simulated: bool
    kind: str | None
    question_id: uuid.UUID | None
    sources: list[SourceOut]

    @classmethod
    def of(cls, message: Message) -> "MessageOut":
        facts = message.metadata_json
        return cls(
            id=message.id,
            sender_type=message.sender_type,
            content=message.content,
            content_format=message.content_format,
            created_at=message.created_at,
            evidence_status=facts.get("evidence_status"),
            # The model is not asked when the search finds nothing. The reply is then a fixed text.
            model_asked=facts.get("model") is not None,
            simulated=facts.get("simulated", False),
            kind=facts.get("kind"),
            question_id=facts.get("question_id"),
            sources=[SourceOut.model_validate(source) for source in message.sources],
        )


class AskOut(BaseModel):
    question: MessageOut
    reply: MessageOut


# --- Tickets -----------------------------------------------------------------------------------


class TicketIn(BaseModel):
    title: _text(200, 3)
    description: _text(5000, 3)
    # "urgent" needs a reason and extra rules, which slice 3.2 adds.
    priority: Literal["low", "normal", "high"] = "normal"
    message_id: uuid.UUID | None = None


class TicketReplyIn(BaseModel):
    body: _text(5000)


class TicketResolveIn(BaseModel):
    summary: _text(5000, 3)


class SharedAnswer(BaseModel):
    content: str
    evidence_status: str | None
    model_asked: bool | None = None  # unknown for tickets from before this was saved
    simulated: bool
    created_at: datetime
    sources: list[SourceOut]


class SharedContext(BaseModel):
    question: str | None
    answer: SharedAnswer | None


class TicketSummary(Schema):
    id: uuid.UUID
    ticket_number: str
    title: str
    priority: str
    status: str
    created_by: Person
    assigned_to: Person | None
    created_at: datetime
    updated_at: datetime


class TicketOut(TicketSummary):
    description: str
    shared_context: SharedContext | None
    resolution_summary: str | None
    resolved_at: datetime | None
    allowed_actions: list[str]

    @classmethod
    def of(cls, ticket: Ticket, actions: list[str]) -> "TicketOut":
        summary = TicketSummary.model_validate(ticket)
        return cls(
            **summary.model_dump(),
            description=ticket.description,
            shared_context=ticket.visibility_context_json,
            resolution_summary=ticket.resolution_summary,
            resolved_at=ticket.resolved_at,
            allowed_actions=actions,
        )


class TicketMessageOut(Schema):
    id: uuid.UUID
    body: str
    created_at: datetime
    sender: Person

    @classmethod
    def of(cls, message: TicketMessage) -> "TicketMessageOut":
        return cls.model_validate(message)


# --- Dashboard and system ----------------------------------------------------------------------


class JuniorPanel(BaseModel):
    recent_conversations: list[ConversationOut]
    open_tickets: PageOf[TicketSummary]


class MentorPanel(BaseModel):
    unassigned: PageOf[TicketSummary]
    assigned: PageOf[TicketSummary]


class KnowledgePanel(BaseModel):
    in_use: int
    awaiting_approval: PageOf[KnowledgeSourceOut]
    failed: int


class DashboardOut(BaseModel):
    """Each part is present only when the signed-in user's roles allow it."""

    employee: JuniorPanel
    mentor: MentorPanel | None
    knowledge: KnowledgePanel | None


class AIStatusOut(BaseModel):
    mode: Literal["live", "simulated", "not_configured"]


class HealthOut(BaseModel):
    status: Literal["ok", "degraded", "down"]
    components: dict[str, str] | None = None


class AITestOut(BaseModel):
    reply: str
    provider: str
    model: str
    duration_ms: int
