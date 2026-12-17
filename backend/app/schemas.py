"""Request and response shapes. These lists decide which fields ever leave the backend."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import (
    AliasChoices,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
)

from app.models import (
    EvaluationRun,
    KnowledgeSource,
    Message,
    Team,
    Ticket,
    TicketMessage,
    User,
    utcnow,
)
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


class TeamOut(BaseModel):
    id: uuid.UUID
    name: str
    department: str

    @classmethod
    def of(cls, team: Team) -> "TeamOut":
        return cls(id=team.id, name=team.name, department=team.department.name)


class Me(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    job_title: str | None
    experience_level: str | None
    roles: list[str]
    permissions: list[str]
    is_demo: bool
    team: TeamOut | None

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
            team=TeamOut.of(user.team) if user.team else None,
        )


# --- Knowledge ---------------------------------------------------------------------------------


class CategoryOut(Schema):
    id: uuid.UUID
    name: str


class AccessOut(BaseModel):
    """Who may use a team or restricted document. Grants to single people are only counted."""

    scope: Literal["organisation", "team", "restricted"]
    teams: list[TeamOut]
    roles: list[str]
    people: int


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
    review_note: str | None
    category: CategoryOut | None
    version: int
    replaces_source_id: uuid.UUID | None
    expires_at: datetime | None
    is_expired: bool = False
    uploaded_at: datetime
    processed_at: datetime | None
    approved_at: datetime | None
    archived_at: datetime | None
    owner: Person
    access: AccessOut | None = None

    @classmethod
    def of(cls, source: KnowledgeSource) -> "KnowledgeSourceOut":
        expired = source.expires_at is not None and source.expires_at <= utcnow()
        grants = source.grants
        access = AccessOut(
            scope=source.access_scope,  # type: ignore[arg-type]
            teams=sorted(
                (TeamOut.of(grant.team) for grant in grants if grant.team),
                key=lambda team: team.name,
            ),
            roles=sorted(grant.role.name for grant in grants if grant.role),
            people=sum(1 for grant in grants if grant.user_id),
        )
        return cls.model_validate(source).model_copy(
            update={"is_expired": expired, "access": access}
        )


class AccessIn(BaseModel):
    scope: Literal["organisation", "team", "restricted"]
    team_ids: Annotated[list[uuid.UUID], Field(max_length=50)] = []
    roles: Annotated[list[str], Field(max_length=10)] = []


class AccessOptionsOut(BaseModel):
    teams: list[TeamOut]
    roles: list[str]


class KnowledgeSourceUpdate(BaseModel):
    """Only the fields that are sent are changed. A null expiry date removes it."""

    title: _text(200) | None = None
    description: _text(2000, 0) | None = None
    category_id: uuid.UUID | None = None
    expires_at: datetime | None = None


class RejectIn(BaseModel):
    reason: _text(1000)


# --- Conversations -----------------------------------------------------------------------------


class ConversationOut(Schema):
    id: uuid.UUID
    title: str
    status: str
    created_at: datetime
    # The last activity: a question, an answer, or a change of name or status.
    updated_at: datetime
    # A question from it was sent to a mentor.
    escalated: bool = False


class ConversationUpdate(BaseModel):
    title: _text(200, 1) | None = None
    status: Literal["active", "archived"] | None = None


class AskIn(BaseModel):
    # The real limit is MAX_QUESTION_CHARS, checked with a clear message when the question is sent.
    content: _text(20000)
    # The latest question, when this one edits it or asks it again. The earlier version is kept.
    replaces: uuid.UUID | None = None


class SourceOut(Schema):
    citation_number: int
    # Opens the document, if the reader may still use it. Null after the document was deleted.
    source_id: uuid.UUID | None = Field(
        default=None, validation_alias=AliasChoices("knowledge_source_id", "source_id")
    )
    source_title: str
    page_or_section: str | None
    excerpt: str


class AnswerFacts(BaseModel):
    """The §13.2 fields beside the answer text. Empty for messages that are not AI answers, and for
    answers saved before slice 2.5."""

    summary: str = ""
    general_explanation: str = ""
    needs_clarification: bool = False
    clarifying_question: str | None = None
    recommend_escalation: bool = False
    escalation_reason: str | None = None
    # Each reason on its own, for a list on the page.
    escalation_reasons: list[str] = []
    risk_level: Literal["low", "medium", "high"] | None = None
    category: str | None = None
    suggested_next_steps: list[str] = []
    # The search found no approved document the asker may read.
    no_internal_source: bool = False

    @staticmethod
    def stored(facts: dict) -> dict:
        """The fields as saved in a message's metadata, and copied into a ticket."""
        names = AnswerFacts.model_fields.keys() - {"no_internal_source"}
        found = {name: facts[name] for name in names if facts.get(name) is not None}
        if facts.get("evidence_status") and "retrieved" in facts:
            found["no_internal_source"] = not facts["retrieved"]
        elif "no_internal_source" in facts:
            found["no_internal_source"] = bool(facts["no_internal_source"])
        return found


class FeedbackIn(BaseModel):
    rating: Literal["helpful", "not_helpful"]
    reason: _text(1000) | None = None


class FeedbackOut(Schema):
    rating: Literal["helpful", "not_helpful"]
    reason: str | None


class ReportIn(BaseModel):
    reason: Literal["inaccurate", "unsafe", "outdated"]
    details: _text(2000) | None = None


class OwnReportOut(Schema):
    """The asker's own report, shown under the answer."""

    reason: Literal["inaccurate", "unsafe", "outdated"]
    details: str | None
    created_at: datetime


class MessageOut(AnswerFacts):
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
    # For questions: the version this one replaced, and whether a newer version replaced it.
    replaces: uuid.UUID | None = None
    superseded: bool = False
    # For AI answers: the asker's own rating and report. Only the asker sees them.
    feedback: FeedbackOut | None = None
    report: OwnReportOut | None = None

    @classmethod
    def of(cls, message: Message, feedback: Any = None, report: Any = None) -> "MessageOut":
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
            replaces=facts.get("replaces"),
            superseded=bool(facts.get("superseded_by")),
            feedback=FeedbackOut.model_validate(feedback) if feedback else None,
            report=OwnReportOut.model_validate(report) if report else None,
            **AnswerFacts.stored(facts),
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


class SharedAnswer(AnswerFacts):
    content: str
    evidence_status: str | None
    model_asked: bool | None = None  # unknown for tickets from before this was saved
    simulated: bool
    created_at: datetime
    sources: list[SourceOut]


class SharedContext(BaseModel):
    question: str | None
    answer: SharedAnswer | None


class ReportOut(BaseModel):
    """A reported answer as reviewers see it: the copied question and answer, and nothing about the
    rest of the conversation or who reported it (D15)."""

    id: uuid.UUID
    reason: Literal["inaccurate", "unsafe", "outdated"]
    details: str | None
    status: Literal["open", "closed"]
    created_at: datetime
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
    # The longest question the assistant accepts, so the page can say so before sending.
    max_question_chars: int = 4000


class HealthOut(BaseModel):
    status: Literal["ok", "degraded", "down"]
    components: dict[str, str] | None = None


class AITestOut(BaseModel):
    reply: str
    provider: str
    model: str
    duration_ms: int


# --- AI health (slice 2.1) ---------------------------------------------------------------------

ComponentStatus = Literal["up", "down", "not_configured", "simulated"]


class EvaluationRunOut(BaseModel):
    id: uuid.UUID
    kind: str
    search_model: str
    answer_provider: str | None
    answer_model: str | None
    prompt_version: str | None
    min_relevance: float
    question_count: int
    summary: dict[str, Any]
    created_at: datetime

    @classmethod
    def of(cls, run: EvaluationRun) -> "EvaluationRunOut":
        return cls(
            id=run.id,
            kind=run.kind,
            search_model=run.search_model,
            answer_provider=run.answer_provider,
            answer_model=run.answer_model,
            prompt_version=run.prompt_version,
            min_relevance=run.min_relevance,
            question_count=run.question_count,
            summary=run.summary_json,
            created_at=run.created_at,
        )


class AIHealthOut(BaseModel):
    """What answers depend on. Names of models only: never addresses or keys."""

    model_status: ComponentStatus
    provider: str
    model: str | None
    prompt_version: str
    search_status: ComponentStatus
    search_model: str
    min_relevance: float
    documents_in_use: int
    latest_evaluation: EvaluationRunOut | None


class IngestionHealthOut(BaseModel):
    worker_status: ComponentStatus
    counts: dict[str, int]
    failed: PageOf[KnowledgeSourceOut]
