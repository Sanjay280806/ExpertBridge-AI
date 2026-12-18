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
    field_validator,
    model_validator,
)

from app.models import (
    EvaluationRun,
    KnowledgeSource,
    Message,
    Team,
    Ticket,
    TicketEvent,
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


MAX_TAGS = 5
MAX_SHARED_MESSAGES = 20


class TicketIn(BaseModel):
    """The escalation form (spec §7.6). Also used to save changes to a draft."""

    title: _text(200, 3)
    description: _text(5000, 3)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    # Urgent needs a reason, and is not a promise of an immediate answer (D18).
    urgent_reason: _text(1000, 3) | None = None
    category_id: uuid.UUID | None = None
    tags: list[_text(30)] = Field(default_factory=list, max_length=MAX_TAGS)
    attempted_steps: _text(5000) | None = None
    expected_outcome: _text(2000) | None = None
    preferred_mentor_id: uuid.UUID | None = None
    preferred_team_id: uuid.UUID | None = None
    # One AI answer, shared with its question. Or: the chosen messages of one conversation (D14).
    message_id: uuid.UUID | None = None
    message_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_SHARED_MESSAGES)
    # False saves a draft that only its author sees.
    submit: bool = True

    @field_validator("tags")
    @classmethod
    def _tags(cls, tags: list[str]) -> list[str]:
        """Lower case, without "#" and repeats, in the order given."""
        cleaned = (tag.lstrip("#").strip().lower() for tag in tags)
        return list(dict.fromkeys(tag for tag in cleaned if tag))

    @model_validator(mode="after")
    def _rules(self) -> "TicketIn":
        if self.priority == "urgent" and not self.urgent_reason:
            raise ValueError("Say why this is urgent. Urgent tickets are shown first.")
        if self.priority != "urgent":
            self.urgent_reason = None
        if self.message_id and self.message_ids:
            raise ValueError("Share either one answer or chosen messages, not both.")
        return self


class TicketReplyIn(BaseModel):
    body: _text(5000)


class TicketResolveIn(BaseModel):
    summary: _text(5000, 3)


class TicketQuestionIn(BaseModel):
    """What the mentor needs to know. It is posted as a reply."""

    question: _text(5000, 3)


class TicketReasonIn(BaseModel):
    """Reopening and rejecting need a reason."""

    reason: _text(1000, 3)


class TicketAssignIn(BaseModel):
    """Giving a ticket to another mentor. The reason is optional and shown in the timeline."""

    mentor_id: uuid.UUID
    reason: _text(1000) | None = None


class TicketCancelIn(BaseModel):
    reason: _text(1000) | None = None


class SharedAnswer(AnswerFacts):
    content: str
    evidence_status: str | None
    model_asked: bool | None = None  # unknown for tickets from before this was saved
    simulated: bool
    created_at: datetime
    sources: list[SourceOut]


class SharedMessage(BaseModel):
    """One message copied into a ticket. AI answers carry their sources and facts."""

    id: uuid.UUID | None = None  # empty for tickets from before slice 3.2
    sender_type: Literal["user", "assistant"]
    content: str
    created_at: datetime | None = None
    answer: SharedAnswer | None = None


class SharedContext(BaseModel):
    """Exactly the messages the employee chose to share, copied when the ticket was made (D14)."""

    messages: list[SharedMessage]

    @classmethod
    def stored(cls, data: dict[str, Any] | None) -> "SharedContext | None":
        """Tickets from before slice 3.2 hold one question and its answer."""
        if not data:
            return None
        if "messages" in data:
            return cls.model_validate(data)
        messages = []
        if data.get("question"):
            messages.append(SharedMessage(sender_type="user", content=data["question"]))
        if answer := data.get("answer"):
            messages.append(
                SharedMessage(
                    sender_type="assistant",
                    content=answer["content"],
                    created_at=answer.get("created_at"),
                    answer=answer,
                )
            )
        return cls(messages=messages)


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
    category: CategoryOut | None
    created_at: datetime
    updated_at: datetime
    first_response_at: datetime | None


class Workload(BaseModel):
    active: int
    resolved_last_30_days: int
    average_first_response_minutes: int | None


class TicketCounts(BaseModel):
    """Counts for one list of tickets, only ever of tickets the user may see (slice 3.5)."""

    total: int
    by_status: dict[str, int]
    by_priority: dict[str, int]
    # For a mentor's own tickets: what they have on, and how fast they answer.
    workload: Workload | None = None


class TicketOut(TicketSummary):
    description: str
    tags: list[str]
    attempted_steps: str | None
    expected_outcome: str | None
    urgent_reason: str | None
    preferred_mentor: Person | None
    preferred_team: TeamOut | None
    shared_context: SharedContext | None
    resolution_summary: str | None
    resolved_at: datetime | None
    closed_at: datetime | None
    # Why the ticket is with its mentor, or waits in the queue (slice 3.4).
    routing_reason: str | None
    allowed_actions: list[str]

    @classmethod
    def of(cls, ticket: Ticket, actions: list[str]) -> "TicketOut":
        summary = TicketSummary.model_validate(ticket)
        return cls(
            **summary.model_dump(),
            description=ticket.description,
            tags=[tag.name for tag in ticket.tags],
            attempted_steps=ticket.attempted_steps,
            expected_outcome=ticket.expected_outcome,
            urgent_reason=ticket.urgent_reason,
            preferred_mentor=Person.model_validate(ticket.preferred_mentor)
            if ticket.preferred_mentor
            else None,
            preferred_team=TeamOut.of(ticket.preferred_team) if ticket.preferred_team else None,
            shared_context=SharedContext.stored(ticket.visibility_context_json),
            resolution_summary=ticket.resolution_summary,
            resolved_at=ticket.resolved_at,
            closed_at=ticket.closed_at,
            routing_reason=ticket.routing_reason,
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


class TicketAttachmentOut(Schema):
    """A file on a ticket, or on one reply when `message_id` is set. Never the storage key."""

    id: uuid.UUID
    message_id: uuid.UUID | None
    file_name: str = Field(validation_alias="original_filename")
    mime_type: str
    size: int = Field(validation_alias="file_size")
    uploaded_by: Person
    created_at: datetime


class MentorOut(Person):
    """What employees may see to choose a mentor: no contact details, no workload."""

    team: str | None
    expertise_tags: list[str]
    availability_status: Literal["available", "busy", "away"]
    accepting_requests: bool


class TicketFormOptions(BaseModel):
    categories: list[CategoryOut]
    teams: list[TeamOut]
    mentors: list[MentorOut]


class TicketEventOut(BaseModel):
    """One line of the activity timeline. `actor` is empty for changes made by the system."""

    id: uuid.UUID
    kind: Literal["created", "status_changed", "assigned", "attachment_added"]
    actor: Person | None
    from_status: str | None
    to_status: str | None
    reason: str | None
    # For "assigned": the new mentor, or empty when the ticket went back to the queue.
    mentor: Person | None
    # For "attachment_added": the name of the file.
    file_name: str | None = None
    created_at: datetime

    @classmethod
    def of(cls, event: TicketEvent, people: dict[str, User]) -> "TicketEventOut":
        old, new = event.old_value_json or {}, event.new_value_json or {}
        mentor = people.get(new.get("mentor_id") or "")
        return cls(
            id=event.id,
            kind=event.event_type,
            actor=Person.model_validate(event.actor) if event.actor else None,
            from_status=old.get("status"),
            to_status=new.get("status"),
            reason=new.get("reason"),
            mentor=Person.model_validate(mentor) if mentor else None,
            file_name=new.get("file_name"),
            created_at=event.created_at,
        )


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
