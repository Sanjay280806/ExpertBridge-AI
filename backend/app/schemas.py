"""Request and response shapes. These lists decide which fields ever leave the backend."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AfterValidator,
    AliasChoices,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.models import (
    AIAnswerReview,
    AnswerReport,
    ArticleFeedback,
    ArticleFlag,
    EvaluationRun,
    KnowledgeAccessGrant,
    KnowledgeArticle,
    KnowledgeArticleReview,
    KnowledgeArticleVersion,
    KnowledgeSource,
    Message,
    Team,
    Ticket,
    TicketEvent,
    TicketMessage,
    User,
    utcnow,
)
from app.models.review import NEEDS_CORRECTION
from app.services.article_quality import Quality
from app.services.auth import CurrentUser, is_demo_account
from app.services.tickets import chat as ticket_chat
from app.services.tickets import reviews as answer_reviews


def _without_nul(value: Any) -> Any:
    """PostgreSQL cannot store this character, which copied terminal output can contain."""
    return value.replace("\x00", "") if isinstance(value, str) else value


def _text(max_length: int, min_length: int = 1) -> Any:
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length),
        BeforeValidator(_without_nul),
    ]


MAX_TAGS = 5
MAX_TAG_LENGTH = 30


def _clean_tags(tags: list[str]) -> list[str]:
    """Lower case, without "#" and repeats, in the order given."""
    cleaned = [tag.lstrip("#").strip().lower() for tag in tags]
    if any(len(tag) > MAX_TAG_LENGTH for tag in cleaned):  # a lower-case "İ" has two characters
        raise ValueError(f"Keep each tag within {MAX_TAG_LENGTH} characters.")
    return list(dict.fromkeys(tag for tag in cleaned if tag))


Tags = Annotated[
    list[_text(MAX_TAG_LENGTH)], Field(max_length=MAX_TAGS), AfterValidator(_clean_tags)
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
    """Who may use a document or an article. Grants to single people are only counted."""

    scope: Literal["organisation", "team", "restricted"]
    teams: list[TeamOut]
    roles: list[str]
    people: int

    @classmethod
    def of(cls, scope: str, grants: list[KnowledgeAccessGrant]) -> "AccessOut":
        return cls(
            scope=scope,  # type: ignore[arg-type]
            teams=sorted(
                (TeamOut.of(grant.team) for grant in grants if grant.team),
                key=lambda team: team.name,
            ),
            roles=sorted(grant.role.name for grant in grants if grant.role),
            people=sum(1 for grant in grants if grant.user_id),
        )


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
        access = AccessOut.of(source.access_scope, source.grants)
        return cls.model_validate(source).model_copy(
            update={"is_expired": expired, "access": access}
        )


# Not just `str`, which would let characters through that PostgreSQL cannot read.
RoleName = _text(50)


class AccessIn(BaseModel):
    scope: Literal["organisation", "team", "restricted"]
    team_ids: Annotated[list[uuid.UUID], Field(max_length=50)] = []
    roles: Annotated[list[RoleName], Field(max_length=10)] = []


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


# --- Articles (slices 4.1 and 4.2) ---------------------------------------------------------------

ArticleStatus = Literal["draft", "pending_review", "approved", "rejected", "archived"]
# "changes_requested" makes the article a draft again (decision D4).
ArticleDecision = Literal["approved", "rejected", "changes_requested"]
# What readers report.
ArticleProblem = Literal["outdated", "incorrect"]

# The limit for an article is lower (`app.services.article_form`). This one keeps requests small.
DocumentIds = Annotated[list[uuid.UUID], Field(max_length=100)]


class ArticleForm(BaseModel):
    """The whole form of an article. No field has a default: one that was left out by mistake must
    never open the article to more people, or change its owner."""

    title: _text(200, 3)
    summary: _text(500, 10)
    body_markdown: _text(20000, 20)
    category_id: uuid.UUID | None
    tags: Tags
    # Null is the author.
    owner_user_id: uuid.UUID | None
    related_source_ids: DocumentIds
    access: AccessIn
    # What is different. Only used for a new version of an approved article, where it is required.
    change_summary: _text(500, 3) | None = None

    @field_validator("title", mode="before")
    @classmethod
    def _one_line(cls, title: Any) -> Any:
        """A title is one line, also inside the prompt for the AI."""
        return " ".join(title.split()) if isinstance(title, str) else title


class ArticleIn(ArticleForm):
    # Null for an article that is not written from a ticket.
    source_ticket_id: uuid.UUID | None


class ArticleUpdate(ArticleForm):
    # `updated_at` of the article that the form started from. Its author and its owner can have it
    # open at the same time.
    seen_updated_at: AwareDatetime
    # The related documents that the form started with. It cannot remove any others.
    seen_source_ids: DocumentIds


class ArticleVersionIn(ArticleUpdate):
    """The first text of a new version. `seen_…` belong to the approved article."""

    change_summary: _text(500, 3)


class ArticleSubmitIn(BaseModel):
    # `updated_at` of the article that the writer saw. The author and the owner can both change it,
    # and neither should send a text that they have not read.
    seen_updated_at: AwareDatetime


class ArticleReviewIn(BaseModel):
    decision: ArticleDecision
    comments: _text(2000, 0) | None = None
    # `updated_at` of the article as the reviewer read it.
    seen_updated_at: AwareDatetime

    @model_validator(mode="after")
    def _rules(self) -> "ArticleReviewIn":
        self.comments = self.comments or None
        if self.decision != "approved" and not self.comments:
            raise ValueError("Say what has to change, so that the author can improve the article.")
        return self


class ArticleFeedbackIn(BaseModel):
    helpful: StrictBool
    # What was missing. Only kept for "not helpful".
    comment: _text(1000, 0) | None = None


class ArticleFeedbackOut(Schema):
    helpful: bool
    comment: str | None


class ArticleFlagIn(BaseModel):
    reason: ArticleProblem
    # What is wrong, so that the owner can correct it.
    comment: _text(1000, 3)


class OwnArticleFlag(Schema):
    reason: ArticleProblem
    comment: str
    created_at: datetime


class ArticleFlagOut(OwnArticleFlag):
    """For the people who look after the article. It does not say who reported it."""

    id: uuid.UUID
    version: int = Field(validation_alias="article_version")


class CloseFlagsIn(BaseModel):
    # The reports that the reviewer has read.
    flag_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=100)]


class ArticleArchiveIn(BaseModel):
    reason: _text(2000, 3)
    # `updated_at` of the article as the person read it.
    seen_updated_at: AwareDatetime


class ArticleComment(Schema):
    """What a reader missed. It does not say who wrote it."""

    comment: str
    created_at: datetime = Field(validation_alias="updated_at")


class ArticleQuality(Schema):
    # Ratings of the current version.
    helpful: int
    not_helpful: int
    # The newest ones.
    comments: list[ArticleComment]
    # How often readers opened the article, and in how many AI answers it was cited.
    views: int
    citations: int


class ArticleFormOptions(BaseModel):
    """What the article form offers. Documents have a search of their own."""

    categories: list[CategoryOut]
    teams: list[TeamOut]
    roles: list[str]
    # Everyone who may look after an article.
    owners: list[Person]


class RelatedDocument(Schema):
    id: uuid.UUID
    title: str


class ArticleSummary(BaseModel):
    id: uuid.UUID
    title: str
    summary: str
    status: ArticleStatus
    # A draft that a reviewer sent back, until somebody changes it.
    changes_requested: bool
    # Counts the approved texts. A draft has the number that it gets when it is approved.
    version: int
    # Replaces the text of an approved article, once it is approved itself (decision D10).
    is_new_version: bool
    category: CategoryOut | None
    tags: list[str]
    author: Person
    owner: Person
    access: AccessOut
    created_at: datetime
    updated_at: datetime
    # When it was approved.
    published_at: datetime | None

    @classmethod
    def of(cls, article: KnowledgeArticle) -> "ArticleSummary":
        return cls(
            id=article.id,
            title=article.title,
            summary=article.summary,
            status=article.status,  # type: ignore[arg-type]
            changes_requested=article.changes_requested,
            version=article.current_version,
            is_new_version=article.revises_id is not None,
            category=CategoryOut.model_validate(article.category) if article.category else None,
            tags=[tag.name for tag in article.tags],
            author=Person.model_validate(article.author),
            owner=Person.model_validate(article.owner),
            access=AccessOut.of(article.access_scope, article.grants),
            created_at=article.created_at,
            updated_at=article.updated_at,
            published_at=article.published_at,
        )


class ArticleListItem(ArticleSummary):
    # False for a waiting article that you wrote, own or changed: another reviewer decides (D16).
    can_review: bool
    # Only in the list of reported articles.
    open_flags: int | None

    @classmethod
    def build(
        cls, article: KnowledgeArticle, *, can_review: bool, open_flags: int | None
    ) -> "ArticleListItem":
        summary = ArticleSummary.of(article).model_dump()
        return cls(**summary, can_review=can_review, open_flags=open_flags)


class CategoryCount(BaseModel):
    category: CategoryOut
    articles: int


class TagCount(BaseModel):
    name: str
    articles: int


class ArticleTopics(BaseModel):
    """What the knowledge base holds. Only articles that the reader may open are counted."""

    total: int
    categories: list[CategoryCount]
    # The most used ones.
    tags: list[TagCount]


class ArticleReviewOut(Schema):
    id: uuid.UUID
    decision: ArticleDecision | Literal["archived", "restored"]
    comments: str | None
    reviewer: Person
    created_at: datetime


class ArticleTicket(Schema):
    id: uuid.UUID
    ticket_number: str


class ArticleLink(Schema):
    """An article as another page links to it, such as the ticket that it was written from."""

    id: uuid.UUID
    title: str
    status: ArticleStatus


class NextVersion(ArticleLink):
    version: int = Field(validation_alias="current_version")
    changes_requested: bool


class ArticleVersionOut(BaseModel):
    """An approved version. Its text is only for people who write or review the article."""

    version: int
    title: str
    change_summary: str | None
    changed_by: Person
    approved_by: Person | None
    approved_at: datetime
    summary: str | None
    body_markdown: str | None

    @classmethod
    def of(cls, version: KnowledgeArticleVersion, *, with_text: bool) -> "ArticleVersionOut":
        return cls(
            version=version.version_number,
            title=version.title,
            change_summary=version.change_summary,
            changed_by=Person.model_validate(version.changed_by),
            approved_by=Person.model_validate(version.approver) if version.approver else None,
            approved_at=version.created_at,
            summary=version.summary if with_text else None,
            body_markdown=version.body_markdown if with_text else None,
        )


class ArticleOut(ArticleSummary):
    body_markdown: str
    # What is different in a new version. Empty for every other article.
    change_summary: str | None
    # The approved article that a new version belongs to, if the reader may open it.
    revises: ArticleLink | None
    # The version of an approved article that nobody approved yet, if the reader may open it.
    next_version: NextVersion | None
    approved_by: Person | None
    # Only for readers who may open that ticket.
    source_ticket: ArticleTicket | None
    # Only those that the reader may open too.
    related_documents: list[RelatedDocument]
    # Approved articles about the same topic that the reader may open, the closest first.
    related_articles: list[ArticleLink]
    # What the reader said about the current version, and reported.
    own_feedback: ArticleFeedbackOut | None
    own_flag: OwnArticleFlag | None
    # The rest is only for the people who look after the article: its author and owner, reviewers
    # and knowledge managers. First every decision, newest first.
    reviews: list[ArticleReviewOut]
    # Whether the AI can find it. Empty before approval.
    search_state: Literal["preparing", "ready", "failed"] | None
    open_flags: list[ArticleFlagOut]
    # Empty before approval.
    quality: ArticleQuality | None
    allowed_actions: list[str]

    @classmethod
    def build(
        cls,
        article: KnowledgeArticle,
        *,
        actions: list[str],
        ticket: Ticket | None,
        documents: list[KnowledgeSource],
        related: list[KnowledgeArticle],
        reviews: list[KnowledgeArticleReview] | None,
        revises: KnowledgeArticle | None,
        next_version: KnowledgeArticle | None,
        own_feedback: ArticleFeedback | None,
        own_flag: ArticleFlag | None,
        open_flags: list[ArticleFlag],
        quality: Quality | None,
    ) -> "ArticleOut":
        """Every part is already limited to what the reader may see. `reviews` is None for a reader
        who may not see how the article was reviewed."""
        states = {"pending": "preparing", "indexed": "ready", "failed": "failed"}
        shown = article.status == "approved" and reviews is not None
        return cls(
            **ArticleSummary.of(article).model_dump(),
            body_markdown=article.body_markdown,
            change_summary=article.change_summary,
            revises=ArticleLink.model_validate(revises) if revises else None,
            next_version=NextVersion.model_validate(next_version) if next_version else None,
            approved_by=Person.model_validate(article.approver) if article.approver else None,
            source_ticket=ArticleTicket.model_validate(ticket) if ticket else None,
            related_documents=[RelatedDocument.model_validate(item) for item in documents],
            related_articles=[ArticleLink.model_validate(item) for item in related],
            reviews=[ArticleReviewOut.model_validate(review) for review in reviews or []],
            search_state=states.get(article.index_status) if shown else None,
            own_feedback=ArticleFeedbackOut.model_validate(own_feedback) if own_feedback else None,
            own_flag=OwnArticleFlag.model_validate(own_flag) if own_flag else None,
            open_flags=[ArticleFlagOut.model_validate(flag) for flag in open_flags],
            quality=ArticleQuality.model_validate(quality) if quality else None,
            allowed_actions=actions,
        )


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


class LinkedTicket(Schema):
    """A ticket made from this conversation, with its current status and mentor (slice 3.6).

    The notices in the chat only follow changes of status, so the mentor is read here: a ticket
    passed on before it was accepted stays "assigned", but goes to someone else.
    """

    id: uuid.UUID
    ticket_number: str
    title: str
    status: str
    assigned_to: Person | None


class ConversationDetail(ConversationOut):
    """One conversation, with the owner's own tickets from it, oldest first."""

    tickets: list[LinkedTicket] = []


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
    # Set instead for an approved article (slice 4.1), which the interface labels "Knowledge-base
    # approved". Copies on tickets and reports from before that do not have it.
    article_id: uuid.UUID | None = Field(
        default=None, validation_alias=AliasChoices("knowledge_article_id", "article_id")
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


# --- Reviews of AI answers (slice 3.7) ------------------------------------------------------------

# All five verdicts (decision D1). "insufficient": the documents held too little to answer.
Verdict = Literal["correct", "partially_correct", "incorrect", "insufficient", "not_applicable"]
# Calculated from the review records, never stored. "Knowledge-base approved" is not one of them: it
# belongs to a source, see SourceOut.article_id.
ReviewLabel = Literal["ai_generated", "human_reviewed", "human_corrected"]


class ReviewIn(BaseModel):
    """A person's review of one AI answer (spec section 7.8)."""

    verdict: Verdict
    corrected_answer: _text(8000) | None = None
    # What was missing or wrong.
    explanation: _text(4000) | None = None
    suitable_for_reuse: bool = False

    @model_validator(mode="after")
    def _rules(self) -> "ReviewIn":
        if self.verdict in NEEDS_CORRECTION and not self.corrected_answer:
            raise ValueError("Write the corrected answer: the AI answer was not fully correct.")
        if self.verdict != "correct" and not self.explanation:
            raise ValueError("Say what was missing or wrong in the AI answer.")
        # A correct answer needs no correction, so its label stays "Human-reviewed".
        if self.verdict == "correct":
            self.corrected_answer = None
        return self


class AnswerReviewIn(ReviewIn):
    """By the mentor of a ticket, of an AI answer that the employee shared on it."""

    ticket_id: uuid.UUID


class ReportReviewIn(ReviewIn):
    """By a reviewer, of a reported AI answer (slice 4.7)."""

    # The latest review that the reviewer saw. Empty for an open report, which has none.
    seen_review_id: uuid.UUID | None = None


class ReviewOut(BaseModel):
    """One review. The AI answer stays unchanged."""

    id: uuid.UUID
    verdict: Verdict
    corrected_answer: str | None
    explanation: str | None
    suitable_for_reuse: bool
    reviewer: Person
    created_at: datetime
    label: ReviewLabel

    @classmethod
    def of(cls, review: AIAnswerReview, **more: Any) -> Self:
        return cls(
            id=review.id,
            verdict=review.verdict,
            corrected_answer=review.corrected_answer,
            explanation=review.explanation or None,
            suitable_for_reuse=review.suitable_for_reuse,
            reviewer=Person.model_validate(review.reviewer),
            created_at=review.created_at,
            label=answer_reviews.label_of(review),
            **more,
        )


class AnswerReviewOut(ReviewOut):
    """A review on a ticket, as everyone who may see the ticket sees it."""

    # Empty if the answer was deleted later.
    message_id: uuid.UUID | None
    ticket_id: uuid.UUID

    @classmethod
    def of(cls, review: AIAnswerReview, **more: Any) -> Self:
        return super().of(review, message_id=review.message_id, ticket_id=review.ticket_id, **more)


class HumanReviewOut(BaseModel):
    """The latest review of an AI answer, shown under it in the asker's own chat, with a link to
    the ticket it was made on. Without a ticket, the asker had reported the answer."""

    verdict: Verdict
    corrected_answer: str | None
    explanation: str | None
    reviewer_name: str
    created_at: datetime
    ticket_id: uuid.UUID | None
    ticket_number: str | None
    label: ReviewLabel

    @classmethod
    def of(cls, review: AIAnswerReview, ticket: Ticket | None) -> "HumanReviewOut":
        return cls(
            verdict=review.verdict,
            corrected_answer=review.corrected_answer,
            explanation=review.explanation or None,
            reviewer_name=review.reviewer.name,
            created_at=review.created_at,
            ticket_id=ticket.id if ticket else None,
            ticket_number=ticket.ticket_number if ticket else None,
            label=answer_reviews.label_of(review),
        )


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
    # For notices and resolutions from a ticket (kind "ticket_update" or "ticket_resolution"):
    # which ticket, and for a notice the status it reports. Empty for every other message.
    ticket_id: uuid.UUID | None = None
    ticket_number: str | None = None
    ticket_status: str | None = None
    # For a mentor's resolution: the mentor's name. Mentor messages are written by a person.
    sender_name: str | None = None
    # For AI answers: the label calculated from the reviews, and the latest review on one of the
    # asker's own tickets (slice 3.7) or of their report (slice 4.7). Empty for other messages.
    review_label: ReviewLabel | None = None
    human_review: HumanReviewOut | None = None

    @classmethod
    def of(
        cls,
        message: Message,
        feedback: Any = None,
        report: Any = None,
        review: tuple[AIAnswerReview, Ticket | None] | None = None,
    ) -> "MessageOut":
        facts = message.metadata_json
        is_answer = message.sender_type == "assistant"
        latest = review if is_answer else None
        from_ticket = facts.get("kind") in ticket_chat.KINDS
        is_notice = facts.get("kind") == ticket_chat.UPDATE
        mentor = message.sender if message.sender_type == "mentor" else None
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
            ticket_id=facts.get("ticket_id") if from_ticket else None,
            ticket_number=facts.get("ticket_number") if from_ticket else None,
            ticket_status=facts.get("status") if is_notice else None,
            sender_name=mentor.name if mentor else None,
            review_label=answer_reviews.label_of(latest[0] if latest else None)
            if is_answer
            else None,
            human_review=HumanReviewOut.of(*latest) if latest else None,
            **AnswerFacts.stored(facts),
        )


class AskOut(BaseModel):
    question: MessageOut
    reply: MessageOut


# --- Tickets -----------------------------------------------------------------------------------


MAX_SHARED_MESSAGES = 20


class TicketIn(BaseModel):
    """The escalation form (spec §7.6). Also used to save changes to a draft."""

    title: _text(200, 3)
    description: _text(5000, 3)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    # Urgent needs a reason, and is not a promise of an immediate answer (D18).
    urgent_reason: _text(1000, 3) | None = None
    category_id: uuid.UUID | None = None
    tags: Tags = []
    attempted_steps: _text(5000) | None = None
    expected_outcome: _text(2000) | None = None
    preferred_mentor_id: uuid.UUID | None = None
    preferred_team_id: uuid.UUID | None = None
    # One AI answer, shared with its question. Or: the chosen messages of one conversation (D14).
    message_id: uuid.UUID | None = None
    message_ids: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_SHARED_MESSAGES)
    # False saves a draft that only its author sees.
    submit: bool = True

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
    # For AI answers: calculated from the reviews on this ticket (slice 3.7). Empty for questions.
    review_label: ReviewLabel | None = None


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

    def labelled(self, latest: dict[uuid.UUID, AIAnswerReview]) -> "SharedContext":
        """Each AI answer with the label from its latest review on this ticket."""
        for message in self.messages:
            if message.sender_type == "assistant":
                review = latest.get(message.id) if message.id else None
                message.review_label = answer_reviews.label_of(review)
        return self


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
    # The latest one. An open report has none.
    review: ReviewOut | None

    @classmethod
    def of(cls, report: AnswerReport, review: AIAnswerReview | None) -> "ReportOut":
        return cls(
            id=report.id,
            reason=report.reason,
            details=report.details,
            status=report.status,
            created_at=report.created_at,
            question=report.shared_json.get("question"),
            answer=report.shared_json.get("answer"),
            review=ReviewOut.of(review) if review else None,
        )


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


class Workload(Schema):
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

    @classmethod
    def of(
        cls, total: int, by_status: dict[str, int], by_priority: dict[str, int], workload: Any
    ) -> "TicketCounts":
        """From the four parts that `tickets.service.counts` returns."""
        return cls(
            total=total,
            by_status=by_status,
            by_priority=by_priority,
            workload=Workload.model_validate(workload) if workload else None,
        )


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
    # The conversation the ticket came from. Only for the employee who asked: mentors never get
    # the conversation, not even its ID (D14).
    conversation_id: uuid.UUID | None
    allowed_actions: list[str]
    # Mentors' reviews of the shared AI answers, newest first, for everyone who may see the ticket.
    answer_reviews: list[AnswerReviewOut] = []
    # The article written from this ticket, only if the reader may open it (slice 4.1).
    article: ArticleLink | None = None
    # Only for the ticket's mentor, when its article is not open to them: whom to ask for it.
    article_owner: Person | None = None

    @classmethod
    def of(
        cls,
        ticket: Ticket,
        actions: list[str],
        viewer_id: uuid.UUID,
        reviews: list[AIAnswerReview] | None = None,
        article: KnowledgeArticle | None = None,
        article_owner: User | None = None,
    ) -> "TicketOut":
        """`reviews` are the ticket's reviews, newest first."""
        summary = TicketSummary.model_validate(ticket)
        reviews = reviews or []
        shared = SharedContext.stored(ticket.visibility_context_json)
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
            shared_context=shared.labelled(answer_reviews.latest_by_message(reviews))
            if shared
            else None,
            resolution_summary=ticket.resolution_summary,
            resolved_at=ticket.resolved_at,
            closed_at=ticket.closed_at,
            routing_reason=ticket.routing_reason,
            conversation_id=ticket.conversation_id
            if ticket.created_by_user_id == viewer_id
            else None,
            allowed_actions=actions,
            answer_reviews=[AnswerReviewOut.of(review) for review in reviews],
            article=ArticleLink.model_validate(article) if article else None,
            article_owner=Person.model_validate(article_owner) if article_owner else None,
        )


class TicketMessageOut(Schema):
    id: uuid.UUID
    body: str
    # "internal" only for mentors' private notes, which only mentors on the ticket ever receive.
    visibility: Literal["public", "internal"]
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
    kind: Literal["created", "status_changed", "assigned", "attachment_added", "answer_reviewed"]
    actor: Person | None
    from_status: str | None
    to_status: str | None
    reason: str | None
    # For "assigned": the new mentor, or empty when the ticket went back to the queue.
    mentor: Person | None
    # For "attachment_added": the name of the file.
    file_name: str | None = None
    # For "answer_reviewed": the mentor's verdict. The review itself is in the ticket.
    verdict: Verdict | None = None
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
            verdict=new.get("verdict"),
            created_at=event.created_at,
        )


# --- Notifications (slice 3.8) -----------------------------------------------------------------

# The same list as NOTIFICATION_TYPES in the model. Each type is also the key of a preference.
NotificationType = Literal[
    "ticket_assigned",
    "ticket_urgent",
    "ticket_reply",
    "ticket_information_requested",
    "ticket_status_changed",
    "ticket_resolved",
    "ticket_reopened",
    "article_submitted",
    "article_reviewed",
    "article_assigned",
    "article_flagged",
    "answer_reviewed",
]


class NotificationOut(Schema):
    id: uuid.UUID
    type: NotificationType
    title: str
    body: str
    # What opens on a click. Opening it checks access again.
    target_type: Literal["ticket", "article", "conversation"]
    target_id: uuid.UUID
    read_at: datetime | None
    created_at: datetime


class NotificationPage(PageOf[NotificationOut]):
    # Always every unread notification, also when the list is filtered.
    unread: int


class UnreadCount(BaseModel):
    unread: int


class MarkedRead(BaseModel):
    updated: int


class NotificationPreferenceOut(Schema):
    key: NotificationType
    label: str
    description: str
    enabled: bool


class NotificationPreferencesIn(BaseModel):
    """Only the types to change. An unknown type is refused."""

    preferences: dict[NotificationType, StrictBool]


# --- Dashboard and system ----------------------------------------------------------------------


class MentorFeedbackOut(BaseModel):
    """Something a mentor did on one of the user's own tickets. Never an internal note."""

    kind: Literal["reply", "resolution", "review"]
    ticket_id: uuid.UUID
    ticket_number: str
    ticket_title: str
    mentor: Person
    # The beginning of the text, without Markdown marks.
    excerpt: str
    # Only for a review.
    verdict: Verdict | None = None
    label: ReviewLabel | None = None
    created_at: datetime


class NotificationPanel(BaseModel):
    unread: int
    latest: list[NotificationOut]


class JuniorPanel(BaseModel):
    recent_conversations: list[ConversationOut]
    open_tickets: PageOf[TicketSummary]
    recent_mentor_feedback: list[MentorFeedbackOut]
    notifications: NotificationPanel


class MentorPanel(BaseModel):
    unassigned: PageOf[TicketSummary]
    assigned: PageOf[TicketSummary]
    # Sent to this mentor, who has not accepted or declined yet.
    awaiting_acceptance: PageOf[TicketSummary]
    waiting_for_employee: int
    queue_counts: TicketCounts
    own_counts: TicketCounts


class KnowledgePanel(BaseModel):
    in_use: int
    awaiting_approval: PageOf[KnowledgeSourceOut]
    failed: int


class RatingTotals(BaseModel):
    helpful: int
    not_helpful: int


class ReviewerPanel(BaseModel):
    """What waits for a reviewer. Reported AI answers have their own list, `GET /reports`."""

    # Of all employees and all AI answers together, so nobody is named.
    ratings: RatingTotals
    # The longest waiting first.
    awaiting_review: PageOf[ArticleListItem]
    reported_articles: int


class DashboardOut(BaseModel):
    """Each part is present only when the signed-in user's roles allow it."""

    employee: JuniorPanel
    mentor: MentorPanel | None
    reviewer: ReviewerPanel | None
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
