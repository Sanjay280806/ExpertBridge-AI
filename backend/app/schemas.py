"""Request and response shapes. These lists decide which fields ever leave the backend."""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Any, ClassVar, Literal, Self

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
    Invitation,
    KnowledgeAccessGrant,
    KnowledgeArticle,
    KnowledgeArticleReview,
    KnowledgeArticleVersion,
    KnowledgeSource,
    Message,
    Role,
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
from app.services.profile import EMAIL, valid_onboarding_date, valid_time_zone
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


def _known_time_zone(value: str) -> str:
    if not valid_time_zone(value):
        raise ValueError("Choose a time zone from the list, such as Asia/Kolkata.")
    return value


TimeZone = Annotated[_text(64), AfterValidator(_known_time_zone)]
# The languages of the interface (slice 7.6). "auto" answers in the language of the question.
Language = Literal["en", "hi", "ta"]
AnswerLanguage = Literal["auto", "en", "hi", "ta"]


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
    onboarding_date: date | None
    # Served by `GET /users/me/avatar`; the `v` part changes with each new picture.
    avatar_url: str | None
    roles: list[str]
    permissions: list[str]
    is_demo: bool
    team: TeamOut | None
    # The team's department, or the person's own when they have no team.
    department: str | None
    # False until the welcome steps are done (slice 5.3).
    onboarding_completed: bool
    # Empty: the time zone of the browser (slice 7.1).
    time_zone: str | None = None
    language: Language = "en"
    answer_language: AnswerLanguage = "auto"

    @classmethod
    def of(cls, current: CurrentUser, user: User | None = None) -> "Me":
        user = user or current.user
        department = user.team.department.name if user.team else None
        if department is None and user.department_id:
            department = user.department.name if user.department else None
        return cls(
            id=user.id,
            name=user.name,
            email=user.email,
            job_title=user.job_title,
            experience_level=user.experience_level,
            onboarding_date=user.onboarding_date,
            avatar_url=_avatar_url(user),
            roles=current.roles,
            permissions=sorted(current.permissions),
            is_demo=is_demo_account(user.email),
            team=TeamOut.of(user.team) if user.team else None,
            department=department,
            onboarding_completed=user.onboarding_completed,
            time_zone=user.time_zone,
            language=user.language,
            answer_language=user.answer_language,
        )


def _avatar_url(user: User) -> str | None:
    if not user.avatar_key:
        return None
    version = user.avatar_key.rsplit("/", 1)[-1].split(".", 1)[0]
    return f"/api/v1/users/me/avatar?v={version}"


# Set by an administrator only. Named here so that sending one gives a clear message.
_MANAGED_FIELDS = (
    "roles",
    "role",
    "permissions",
    "team_id",
    "team",
    "department_id",
    "department",
    "is_active",
    "onboarding_completed",
    "password_hash",
)


class ProfileIn(BaseModel):
    """Only the fields sent change. Anything else is refused, with a reason for managed fields."""

    model_config = ConfigDict(extra="forbid")

    name: _text(200, 1) | None = None
    email: _text(320, 3) | None = None
    # Needed only to change the email.
    current_password: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    job_title: _text(200, 0) | None = None
    experience_level: _text(50, 0) | None = None
    onboarding_date: date | None = None
    time_zone: TimeZone | None = None
    language: Language | None = None
    answer_language: AnswerLanguage | None = None

    @model_validator(mode="before")
    @classmethod
    def _not_managed(cls, data: Any) -> Any:
        if isinstance(data, dict):
            for name in _MANAGED_FIELDS:
                if name in data:
                    raise ValueError(
                        f"`{name}` cannot be changed here. Your role, department and team are "
                        "set by an administrator."
                    )
        return data

    @field_validator("name", "email", "language", "answer_language")
    @classmethod
    def _required(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("This field cannot be empty.")
        return value

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        if not EMAIL.match(value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("job_title", "experience_level")
    @classmethod
    def _empty_is_none(cls, value: str | None) -> str | None:
        return value or None

    @field_validator("onboarding_date")
    @classmethod
    def _onboarding(cls, value: date | None) -> date | None:
        return valid_onboarding_date(value)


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
    """An approved version. Its text is only for people who write or review the article.

    So are the title and the change summary of every earlier version: an earlier version may have
    been for fewer people, and these can name a customer too. Others see the live version's title,
    and who changed and approved each version, and when.
    """

    version: int
    title: str | None
    change_summary: str | None
    changed_by: Person
    approved_by: Person | None
    approved_at: datetime
    summary: str | None
    body_markdown: str | None

    @classmethod
    def of(
        cls, version: KnowledgeArticleVersion, *, with_text: bool, live: bool
    ) -> "ArticleVersionOut":
        shown = with_text or live
        return cls(
            version=version.version_number,
            title=version.title if shown else None,
            change_summary=version.change_summary if shown else None,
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
    # Left out: the organisation's default priority (slice 6.4), normal unless changed.
    priority: Literal["low", "normal", "high", "urgent"] | None = None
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


# --- Mentor directory and requests (slice 5.8) ---------------------------------------------------


class WorkSchedule(BaseModel):
    """Regular working hours (slice 7.4). Days count from 0 for Monday. An end before the start
    means that the work goes past midnight."""

    model_config = ConfigDict(extra="forbid")

    days: Annotated[list[Annotated[int, Field(ge=0, le=6)]], Field(min_length=1, max_length=7)]
    start: Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
    end: Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
    time_zone: TimeZone

    @field_validator("days")
    @classmethod
    def _sorted_days(cls, value: list[int]) -> list[int]:
        return sorted(set(value))

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if self.start == self.end:
            raise ValueError("The end must be different from the start.")
        return self


class MentorProfileOut(MentorOut):
    """A directory entry. Only what the organisation permits: no email, no workload, no tickets."""

    bio: str
    working_hours: str | None
    schedule: WorkSchedule | None = None


class SkillRef(Schema):
    id: uuid.UUID
    name: str


class MentorFilterOptions(BaseModel):
    skills: list[SkillRef]
    categories: list[CategoryOut]
    teams: list[TeamOut]


class MentorProfileIn(BaseModel):
    """Your own profile as a mentor. Every field is sent each time."""

    model_config = ConfigDict(extra="forbid")

    bio: _text(1000, 0)
    expertise_tags: Annotated[list[_text(50)], Field(max_length=15)]
    availability_status: Literal["available", "busy", "away"]
    working_hours: _text(100, 0) | None = None
    schedule: WorkSchedule | None = None
    accepting_requests: bool


class MentorRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mentor_id: uuid.UUID
    message: _text(1000, 0) = ""


class MentorDeclineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: _text(500)


class MentorRequestOut(BaseModel):
    id: uuid.UUID
    junior: Person
    mentor: Person
    message: str
    status: Literal["pending", "accepted", "declined", "cancelled"]
    # Only for a declined request.
    decision_reason: str | None
    created_at: datetime
    decided_at: datetime | None


# --- Mentoring sessions (slice 7.1) --------------------------------------------------------------


class SessionSlot(BaseModel):
    start_at: AwareDatetime
    end_at: AwareDatetime

    def as_utc(self) -> tuple[datetime, datetime]:
        return self.start_at.astimezone(UTC), self.end_at.astimezone(UTC)


class MentoringSessionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mentor_id: uuid.UUID
    topic: _text(200)
    notes: _text(2000, 0) = ""
    slots: Annotated[list[SessionSlot], Field(min_length=1, max_length=3)]
    time_zone: TimeZone
    ticket_id: uuid.UUID | None = None


class SessionActionIn(BaseModel):
    """`accept` needs one of the preferred times in `slot`, `propose` any time, and `decline` a
    reason in `note`. `accept`, `propose` and `set_location` take a `location`."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["accept", "propose", "decline", "confirm", "cancel", "set_location"]
    slot: SessionSlot | None = None
    note: _text(1000, 0) = ""
    location: _text(500, 0) = ""


class MentoringSessionOut(BaseModel):
    id: uuid.UUID
    junior: Person
    mentor: Person
    topic: str
    notes: str
    status: Literal["requested", "proposed", "confirmed", "declined", "cancelled"]
    # The times the junior asked for.
    slots: list[SessionSlot]
    # The time the mentor proposed or both agreed on. Empty while it is only requested.
    start_at: datetime | None
    end_at: datetime | None
    # The one the junior asked in.
    time_zone: str
    location: str | None
    response_note: str | None
    cancelled_by_me: bool
    ticket_id: uuid.UUID | None
    ticket_number: str | None
    is_over: bool
    allowed_actions: list[str]
    created_at: datetime


class TicketFormOptions(BaseModel):
    categories: list[CategoryOut]
    teams: list[TeamOut]
    mentors: list[MentorOut]
    # The organisation's default priority (slice 6.4), preselected in the form.
    default_priority: Literal["low", "normal", "high"] = "normal"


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
    "learning_assigned",
    "mentor_request_received",
    "mentor_request_accepted",
    "mentor_request_declined",
    "password_reset_requested",
    "password_changed",
    "mentor_assigned",
    "mentee_assigned",
    "announcement",
    "session_requested",
    "session_proposed",
    "session_confirmed",
    "session_declined",
    "session_cancelled",
]


class NotificationOut(Schema):
    id: uuid.UUID
    type: NotificationType
    title: str
    body: str
    # What opens on a click. Opening it checks access again.
    target_type: Literal[
        "ticket",
        "article",
        "conversation",
        "learning_module",
        "mentor_request",
        "user",
        "announcement",
        "mentoring_session",
    ]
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
    # Sent by email too (slice 7.7). `null` when email is not set up or cannot reach you.
    email: bool | None = None


class NotificationPreferencesIn(BaseModel):
    """Only the types to change. An unknown type is refused."""

    preferences: dict[NotificationType, StrictBool] = Field(default_factory=dict)
    email: dict[NotificationType, StrictBool] = Field(default_factory=dict)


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


# --- Learning (slice 5.1) ----------------------------------------------------------------------

LearningLevel = Annotated[int, Field(ge=1, le=5)]


class SkillOut(BaseModel):
    """A skill with the signed-in person's own levels. Nobody else's levels are ever sent."""

    id: uuid.UUID
    name: str
    description: str | None
    category: str | None
    target_level: int
    self_assessed_level: int | None
    # From passed quizzes only.
    assessed_level: int | None
    current_level: int | None
    # Chosen by you as a skill to develop (slice 5.3).
    is_learning_goal: bool = False


class SkillAssessmentIn(BaseModel):
    level: LearningLevel


class EnrollmentOut(BaseModel):
    status: Literal["enrolled", "completed"]
    enrolled_at: datetime
    completed_at: datetime | None
    completed_lessons: int


class LearningModuleSummary(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    skill_id: uuid.UUID
    skill_name: str
    difficulty: Literal["beginner", "intermediate", "advanced"]
    estimated_minutes: int
    lesson_count: int
    question_count: int
    enrollment: EnrollmentOut | None


class LessonOut(BaseModel):
    id: uuid.UUID
    title: str
    content_markdown: str
    sort_order: int
    completed: bool


class QuizQuestionOut(BaseModel):
    """Never the correct option or the explanation: those come only with a result."""

    id: uuid.UUID
    question: str
    options: list[str]


class QuizAttemptOut(BaseModel):
    id: uuid.UUID
    module_id: uuid.UUID
    module_title: str
    # 1 for your first attempt at this quiz, 2 for the second, and so on.
    number: int
    score: int
    total_questions: int
    percent: int
    passed: bool
    attempted_at: datetime
    # False for attempts made before answers were kept (slice 5.5).
    can_review: bool


class PrerequisiteOut(BaseModel):
    """A module this one builds on (slice 7.5). Advice: it never locks anything."""

    id: uuid.UUID
    title: str
    completed: bool


class LearningModuleDetail(LearningModuleSummary):
    prerequisites: list[PrerequisiteOut] = Field(default_factory=list)
    lessons: list[LessonOut]
    questions: list[QuizQuestionOut]
    attempts: list[QuizAttemptOut]
    pass_percent: int


class QuizAttemptIn(BaseModel):
    """Question ID to the chosen option, counted from 0. Unanswered questions count as wrong."""

    answers: dict[uuid.UUID, Annotated[int, Field(ge=0, le=20)]] = Field(max_length=100)


class QuizQuestionResult(BaseModel):
    question_id: uuid.UUID
    question: str
    options: list[str]
    chosen: int | None
    correct_option: int
    correct: bool
    explanation: str | None


class QuizReviewOut(BaseModel):
    """One of your own past attempts, as it was answered."""

    attempt: QuizAttemptOut
    # `null` for attempts made before answers were kept.
    results: list[QuizQuestionResult] | None


class QuizResultOut(BaseModel):
    attempt: QuizAttemptOut
    results: list[QuizQuestionResult]
    module: LearningModuleDetail
    skill: SkillOut


class RecommendationOut(BaseModel):
    module: LearningModuleSummary
    skill_id: uuid.UUID
    skill_name: str
    reasons: list[str]


class LearningPathStepOut(BaseModel):
    module: LearningModuleSummary
    # Titles of modules to complete first that you have not completed yet.
    complete_first: list[str]


class LearningPathOut(BaseModel):
    """Modules in a recommended order, with your own progress (slice 7.5)."""

    id: uuid.UUID
    title: str
    description: str
    steps: list[LearningPathStepOut]
    completed_steps: int
    estimated_minutes: int
    # The first module you have not completed. `null` when the path is done.
    next_module_id: uuid.UUID | None
    # Why this path may fit you, from your own skills.
    reasons: list[str]


class LearningProgressOut(BaseModel):
    skills: list[SkillOut]
    modules: list[LearningModuleSummary]
    completed_modules: int
    in_progress_modules: int
    completed_lessons: int
    attempts: list[QuizAttemptOut]


# --- Learning content management (slice 5.4) ---------------------------------------------------

Difficulty = Literal["beginner", "intermediate", "advanced"]


class _Partial(BaseModel):
    """Only the fields sent change. A required field cannot be cleared with `null`."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _no_null_for_required(self) -> "_Partial":
        for name in self.model_fields_set:
            if getattr(self, name) is None and name not in self.nullable:
                raise ValueError(f"`{name}` cannot be empty.")
        return self

    nullable: ClassVar[frozenset[str]] = frozenset()


class SkillIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: _text(100, 1)
    description: _text(2000, 0) = ""
    category_id: uuid.UUID | None = None
    target_level: LearningLevel = 3
    sort_order: Annotated[int, Field(ge=0, le=1000)] = 0


class SkillPatch(_Partial):
    name: _text(100, 1) | None = None
    description: _text(2000, 0) | None = None
    category_id: uuid.UUID | None = None
    target_level: LearningLevel | None = None
    sort_order: Annotated[int, Field(ge=0, le=1000)] | None = None

    nullable: ClassVar[frozenset[str]] = frozenset({"category_id"})


class ModuleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: _text(200, 3)
    description: _text(2000, 0) = ""
    skill_id: uuid.UUID
    difficulty: Difficulty = "beginner"
    estimated_minutes: Annotated[int, Field(ge=1, le=600)] = 30


class ModulePatch(_Partial):
    title: _text(200, 3) | None = None
    description: _text(2000, 0) | None = None
    skill_id: uuid.UUID | None = None
    difficulty: Difficulty | None = None
    estimated_minutes: Annotated[int, Field(ge=1, le=600)] | None = None
    status: Literal["draft", "published", "archived"] | None = None


class LessonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: _text(200, 1)
    content_markdown: _text(50_000, 1)


class LessonPatch(_Partial):
    title: _text(200, 1) | None = None
    content_markdown: _text(50_000, 1) | None = None


class QuestionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: _text(1000, 3)
    options: list[_text(300, 1)] = Field(min_length=2, max_length=6)
    correct_option: Annotated[int, Field(ge=0, le=5)]
    explanation: _text(2000, 0) = ""


class QuestionPatch(_Partial):
    question: _text(1000, 3) | None = None
    options: list[_text(300, 1)] | None = Field(default=None, min_length=2, max_length=6)
    correct_option: Annotated[int, Field(ge=0, le=5)] | None = None
    explanation: _text(2000, 0) | None = None


class OrderIn(BaseModel):
    ids: list[uuid.UUID] = Field(max_length=200)


class ManagedLessonOut(BaseModel):
    id: uuid.UUID
    title: str
    content_markdown: str
    sort_order: int


class ManagedQuestionOut(BaseModel):
    """With the answer: only learning managers receive this."""

    id: uuid.UUID
    question: str
    options: list[str]
    correct_option: int
    explanation: str
    sort_order: int


class ManagedModuleSummary(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    skill_id: uuid.UUID
    skill_name: str
    difficulty: Difficulty
    estimated_minutes: int
    status: Literal["draft", "published", "archived"]
    lesson_count: int
    question_count: int
    # Counts only, never who.
    enrolled: int
    completed: int
    updated_at: datetime


class ModuleRef(Schema):
    id: uuid.UUID
    title: str
    status: Literal["draft", "published", "archived"]


class ManagedModuleOut(ManagedModuleSummary):
    lessons: list[ManagedLessonOut]
    questions: list[ManagedQuestionOut]
    # Modules to complete before this one (slice 7.5).
    prerequisites: list[ModuleRef] = Field(default_factory=list)


class PrerequisitesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[uuid.UUID] = Field(max_length=10)


class PathIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: _text(200)
    description: _text(2000, 0) = ""
    module_ids: list[uuid.UUID] = Field(default_factory=list, max_length=30)


class PathPatch(_Partial):
    """`module_ids` is the whole path in its new order."""

    title: _text(200) | None = None
    description: _text(2000, 0) | None = None
    module_ids: list[uuid.UUID] | None = Field(default=None, max_length=30)
    status: Literal["draft", "published", "archived"] | None = None


class ManagedPathOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    status: Literal["draft", "published", "archived"]
    steps: list[ModuleRef]
    updated_at: datetime


# --- Goals, interests, rating history and assignments (slice 5.6) ----------------------------


class GoalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_learning_goal: bool


class InterestsIn(BaseModel):
    """Exactly these categories become your interests. An empty list removes them all."""

    model_config = ConfigDict(extra="forbid")

    category_ids: list[uuid.UUID] = Field(max_length=20)


class InterestsOut(BaseModel):
    categories: list[CategoryOut]
    selected: list[uuid.UUID]


class SkillAssessmentOut(BaseModel):
    skill_id: uuid.UUID
    skill_name: str
    level: LearningLevel
    created_at: datetime


class LearnerOut(BaseModel):
    """Only what is needed to choose the person. Never their progress."""

    id: uuid.UUID
    name: str
    job_title: str | None
    team: str | None


AssignmentKind = Literal["recommended", "assigned"]


class AssignmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    module_id: uuid.UUID
    kind: AssignmentKind
    note: _text(500, 0) = ""
    due_date: date | None = None


class AssignmentGivenOut(BaseModel):
    """For the person who made it: what was sent to whom. Never the learner's progress."""

    id: uuid.UUID
    learner: LearnerOut
    module_id: uuid.UUID
    module_title: str
    skill_name: str
    difficulty: Difficulty
    kind: AssignmentKind
    note: str
    due_date: date | None
    assigned_by: str | None
    created_at: datetime


class AssignmentMineOut(BaseModel):
    """For the learner: the module with their own progress, and who sent it."""

    id: uuid.UUID
    module: LearningModuleSummary
    kind: AssignmentKind
    note: str
    due_date: date | None
    # "Your mentor Meera Iyer", or the name of the administrator.
    by: str
    created_at: datetime


class LearningCounts(BaseModel):
    in_progress_modules: int
    completed_modules: int
    open_assignments: int


# --- Progress over time, sharing and confidence checks (slice 5.7) ------------------------------


class ProgressEventOut(BaseModel):
    at: datetime
    kind: Literal["enrolled", "lesson", "completed", "quiz", "rating"]
    text: str
    module_id: uuid.UUID | None


class MentorRef(BaseModel):
    id: uuid.UUID
    name: str
    job_title: str | None


class SharingIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    shared: bool


class SharingOut(BaseModel):
    # `null` without a mentor: there is nobody to share with.
    mentor: MentorRef | None
    shared: bool
    shared_since: datetime | None


class MenteeOut(BaseModel):
    learner: LearnerOut
    # Whether this junior shares their progress with you now.
    shared: bool
    shared_since: datetime | None


class SharedProgressOut(BaseModel):
    """A junior's progress, for their mentor, only while they share it. No confidence checks."""

    learner: LearnerOut
    shared_since: datetime
    progress: LearningProgressOut
    history: list[ProgressEventOut]


class LearningSettingsOut(BaseModel):
    confidence_checks: bool


class LearningSettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confidence_checks: bool


ConfidenceSubject = Literal["module", "ticket"]
ConfidenceStage = Literal["before", "after"]


class ConfidenceCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_type: ConfidenceSubject
    subject_id: uuid.UUID
    stage: ConfidenceStage
    rating: LearningLevel


class ConfidenceCheckOut(BaseModel):
    id: uuid.UUID
    subject_type: ConfidenceSubject
    subject_id: uuid.UUID
    # The module's title, or the ticket's number and title.
    subject_title: str
    stage: ConfidenceStage
    rating: int
    created_at: datetime


# --- Onboarding (slice 5.3) --------------------------------------------------------------------


class AssignedMentor(MentorOut):
    bio: str


class OnboardingOut(BaseModel):
    completed: bool
    # `null` when no mentor has been assigned yet.
    mentor: AssignedMentor | None
    categories: list[CategoryOut]
    skills: list[SkillOut]
    interests: list[uuid.UUID]
    learning_goals: list[uuid.UUID]


class OnboardingIn(BaseModel):
    """Every field is optional. Job title and experience change only when sent."""

    model_config = ConfigDict(extra="forbid")

    job_title: _text(200, 0) | None = None
    experience_level: _text(50, 0) | None = None
    interests: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    learning_goals: list[uuid.UUID] = Field(default_factory=list, max_length=20)

    @field_validator("job_title", "experience_level")
    @classmethod
    def _empty_is_none(cls, value: str | None) -> str | None:
        return value or None


class NotificationPanel(BaseModel):
    unread: int
    latest: list[NotificationOut]


class JuniorPanel(BaseModel):
    recent_conversations: list[ConversationOut]
    open_tickets: PageOf[TicketSummary]
    recent_mentor_feedback: list[MentorFeedbackOut]
    notifications: NotificationPanel
    learning_recommendations: list[RecommendationOut]
    # Slice 5.6: modules a mentor or administrator assigned, and your own counts.
    learning_assignments: list[AssignmentMineOut]
    learning_counts: LearningCounts
    # Slice 5.8: your active mentor (`null` without one) and your open request, if any.
    my_mentor: MentorProfileOut | None
    mentor_request: MentorRequestOut | None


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


class AnnouncementOut(BaseModel):
    """What everyone sees on the home page (slice 6.5)."""

    id: uuid.UUID
    title: str
    body: str
    starts_at: datetime
    ends_at: datetime | None
    author: Person | None

    @classmethod
    def of(cls, item: Any) -> "AnnouncementOut":
        return cls(
            id=item.id,
            title=item.title,
            body=item.body,
            starts_at=item.starts_at,
            ends_at=item.ends_at,
            author=Person.model_validate(item.created_by) if item.created_by else None,
        )


class AnnouncementAdminOut(AnnouncementOut):
    status: Literal["scheduled", "showing", "ended", "withdrawn"]
    notified_at: datetime | None
    withdrawn_at: datetime | None
    created_at: datetime

    @classmethod
    def of_admin(cls, item: Any, status: str) -> "AnnouncementAdminOut":
        return cls(
            **AnnouncementOut.of(item).model_dump(),
            status=status,
            notified_at=item.notified_at,
            withdrawn_at=item.withdrawn_at,
            created_at=item.created_at,
        )


class AnnouncementIn(BaseModel):
    """Without `starts_at`, or with a time already past, it starts now."""

    model_config = ConfigDict(extra="forbid")

    title: _text(200)
    body: _text(5000)
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None


class AnnouncementPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: _text(200) | None = None
    body: _text(5000) | None = None
    starts_at: AwareDatetime | None = None
    # `null` removes the end.
    ends_at: AwareDatetime | None = None

    @field_validator("title", "body", "starts_at")
    @classmethod
    def _not_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("This field cannot be empty.")
        return value


class DashboardOut(BaseModel):
    """Each part is present only when the signed-in user's roles allow it."""

    # For everyone (slice 6.5): announcements showing now, newest first.
    announcements: list[AnnouncementOut] = []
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


# --- People (slice 6.1) ------------------------------------------------------------------------

# Long rather than complicated: 12 characters or more, as NIST SP 800-63B suggests.
NewPassword = Annotated[str, Field(min_length=12, max_length=200)]
RoleChoice = Literal["junior", "mentor", "reviewer", "admin"]


def _valid_email(value: str) -> str:
    if not EMAIL.match(value):
        raise ValueError("Enter a valid email address.")
    return value.lower()


class DepartmentRef(BaseModel):
    id: uuid.UUID
    name: str


class AdminUserOut(BaseModel):
    """What an administrator sees about a person: no conversations, tickets or progress (D17)."""

    id: uuid.UUID
    name: str
    email: str
    job_title: str | None
    experience_level: str | None
    roles: list[str]
    team: TeamOut | None
    # The team's department, or the person's own without a team (slice 6.3).
    department: DepartmentRef | None
    # A junior's active mentor, and a mentor's expertise tags (slice 6.3).
    mentor: Person | None
    expertise_tags: list[str]
    is_active: bool
    is_demo: bool
    onboarding_completed: bool
    created_at: datetime
    last_login_at: datetime | None

    @classmethod
    def of(
        cls,
        user: User,
        mentor: User | None = None,
        expertise_tags: list[str] | None = None,
    ) -> "AdminUserOut":
        department = user.team.department if user.team else user.department
        return cls(
            id=user.id,
            name=user.name,
            email=user.email,
            job_title=user.job_title,
            experience_level=user.experience_level,
            roles=[role.name for role in user.roles],
            team=TeamOut.of(user.team) if user.team else None,
            department=DepartmentRef(id=department.id, name=department.name)
            if department
            else None,
            mentor=Person.model_validate(mentor) if mentor else None,
            expertise_tags=expertise_tags or [],
            is_active=user.is_active,
            is_demo=is_demo_account(user.email),
            onboarding_completed=user.onboarding_completed,
            created_at=user.created_at,
            last_login_at=user.last_login_at,
        )


class RoleOut(BaseModel):
    name: str
    description: str

    @classmethod
    def of(cls, role: Role) -> "RoleOut":
        return cls(name=role.name, description=role.description)


class PeopleOptionsOut(BaseModel):
    roles: list[RoleOut]
    teams: list[TeamOut]
    departments: list[DepartmentRef]
    # Active people with the mentor role, to choose a junior's mentor (slice 6.3).
    mentors: list[Person]


class AdminUserIn(BaseModel):
    """Only the fields sent change. Roles and teams are changed in slice 6.3."""

    model_config = ConfigDict(extra="forbid")

    name: _text(200, 1) | None = None
    email: _text(320, 3) | None = None
    job_title: _text(200, 0) | None = None
    experience_level: _text(50, 0) | None = None

    @field_validator("name", "email")
    @classmethod
    def _required(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("This field cannot be empty.")
        return value

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return _valid_email(value)

    @field_validator("job_title", "experience_level")
    @classmethod
    def _empty_is_none(cls, value: str | None) -> str | None:
        return value or None


class InvitationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: _text(320, 3)
    name: _text(200, 1)
    role: RoleChoice = "junior"
    team_id: uuid.UUID | None = None
    job_title: _text(200, 0) | None = None

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return _valid_email(value)

    @field_validator("job_title")
    @classmethod
    def _empty_is_none(cls, value: str | None) -> str | None:
        return value or None


class InvitationOut(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    role: str
    team: TeamOut | None
    job_title: str | None
    invited_by: Person | None
    created_at: datetime
    expires_at: datetime
    status: Literal["pending", "expired", "accepted", "revoked"]

    @classmethod
    def of(cls, invitation: Invitation, status: str) -> "InvitationOut":
        return cls(
            id=invitation.id,
            email=invitation.email,
            name=invitation.name,
            role=invitation.role,
            team=TeamOut.of(invitation.team) if invitation.team else None,
            job_title=invitation.job_title,
            invited_by=Person.model_validate(invitation.invited_by)
            if invitation.invited_by
            else None,
            created_at=invitation.created_at,
            expires_at=invitation.expires_at,
            status=status,
        )


class InvitationCreatedOut(InvitationOut):
    """The link is shown once. Only a hash of it is stored."""

    link: str
    # Whether the link was also sent to the person by email (slice 7.7).
    emailed: bool = False


class InvitationLookupOut(BaseModel):
    """What the invited person sees before choosing a password."""

    name: str
    email: str
    role: str
    team: str | None
    expires_at: datetime


class AcceptInvitationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: NewPassword


class RegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: _text(200, 1)
    email: _text(320, 3)
    password: NewPassword

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return _valid_email(value)


class RegistrationOut(BaseModel):
    enabled: bool


class RegistrationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


# --- Password resets (slice 6.2) ---------------------------------------------------------------


class ForgotPasswordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: _text(320, 3)


class ForgotPasswordOut(BaseModel):
    """The same whether or not the email belongs to an account."""

    message: str


class ResetLinkOut(BaseModel):
    """Shown once to the administrator. Only a hash is stored."""

    link: str
    expires_at: datetime
    emailed: bool = False


class ResetLookupOut(BaseModel):
    """What the person sees before choosing a new password."""

    name: str
    email: str
    expires_at: datetime


class ResetPasswordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: NewPassword


# --- Roles, teams and mentors (slice 6.3) ------------------------------------------------------


class RolesIn(BaseModel):
    """The complete set of roles the person should have. At least one."""

    model_config = ConfigDict(extra="forbid")

    roles: Annotated[list[RoleChoice], Field(min_length=1, max_length=4)]


class PersonTeamIn(BaseModel):
    """A team brings its department. Without a team, a department may be given on its own."""

    model_config = ConfigDict(extra="forbid")

    team_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None


class MentorIn(BaseModel):
    """`null` ends the junior's mentor relationship."""

    model_config = ConfigDict(extra="forbid")

    mentor_user_id: uuid.UUID | None


class ExpertiseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expertise_tags: Annotated[list[_text(50)], Field(max_length=20)]


class DepartmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: _text(100)
    description: _text(1000, 0) = ""


class DepartmentPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: _text(100) | None = None
    description: _text(1000, 0) | None = None

    @field_validator("name", "description")
    @classmethod
    def _not_null(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("This field cannot be empty.")
        return value


class DepartmentOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    teams: int
    people: int


class TeamIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: _text(100)
    department_id: uuid.UUID
    description: _text(1000, 0) = ""


class TeamPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: _text(100) | None = None
    department_id: uuid.UUID | None = None
    description: _text(1000, 0) | None = None

    @field_validator("name", "department_id", "description")
    @classmethod
    def _not_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("This field cannot be empty.")
        return value


class TeamAdminOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    department: DepartmentRef
    members: int


# --- Categories, tags, routing and escalation settings (slice 6.4) ------------------------------

Keywords = Annotated[list[_text(50)], Field(max_length=30)]


class CategoryAdminOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    # Extra words that suggest this category for a question.
    keywords: list[str]
    active: bool
    tickets: int
    rules: int


class CategoryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: _text(100)
    description: _text(1000, 0) = ""
    keywords: Keywords = []


class CategoryPatch(BaseModel):
    """Only the fields sent change. `active: false` keeps every record that uses it."""

    model_config = ConfigDict(extra="forbid")

    name: _text(100) | None = None
    description: _text(1000, 0) | None = None
    keywords: Keywords | None = None
    active: StrictBool | None = None

    @field_validator("name", "description", "keywords", "active")
    @classmethod
    def _not_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("This field cannot be empty.")
        return value


class TagAdminOut(BaseModel):
    id: uuid.UUID
    name: str
    tickets: int
    articles: int


class TagRenameIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: _text(30)


class TagMergeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    into_id: uuid.UUID


class EscalationSettingsOut(BaseModel):
    unresolved_attempts: int
    default_priority: Literal["low", "normal", "high"]
    team_leads_manage: bool
    # Advanced routing (slice 7.4). A limit of 0 means no limit, 0 hours no suggestions.
    mentor_ticket_limit: int
    respect_working_hours: bool
    suggest_after_hours: int


class EscalationSettingsIn(BaseModel):
    """Only the fields sent change. Urgent cannot be the default: it needs a reason (D18)."""

    model_config = ConfigDict(extra="forbid")

    unresolved_attempts: Annotated[int, Field(ge=2, le=10)] | None = None
    default_priority: Literal["low", "normal", "high"] | None = None
    team_leads_manage: StrictBool | None = None
    mentor_ticket_limit: Annotated[int, Field(ge=0, le=100)] | None = None
    respect_working_hours: StrictBool | None = None
    suggest_after_hours: Annotated[int, Field(ge=0, le=720)] | None = None

    @field_validator(
        "unresolved_attempts",
        "default_priority",
        "team_leads_manage",
        "mentor_ticket_limit",
        "respect_working_hours",
        "suggest_after_hours",
    )
    @classmethod
    def _not_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("This field cannot be empty.")
        return value


class TicketSuggestionOut(BaseModel):
    """A ticket that may be better off with another mentor (slice 7.4). For administrators too, so
    never its title or text."""

    ticket_id: uuid.UUID
    ticket_number: str
    category: str | None
    priority: Literal["low", "normal", "high", "urgent"]
    status: Literal["open", "assigned", "in_progress"]
    waiting_hours: int
    current_mentor: Person | None
    suggested_mentor: Person
    reason: str
    # False for an administrator: the ticket itself stays closed to them (D17).
    can_open: bool


class ApplySuggestionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mentor_id: uuid.UUID


class RuleCategory(BaseModel):
    id: uuid.UUID
    name: str
    active: bool


class RoutingRuleOut(BaseModel):
    id: uuid.UUID
    position: int
    category: RuleCategory | None
    tag: str | None
    mentor: Person
    active: bool
    created_at: datetime

    @classmethod
    def of(cls, rule: Any) -> "RoutingRuleOut":
        category = rule.category
        return cls(
            id=rule.id,
            position=rule.position,
            category=RuleCategory(id=category.id, name=category.name, active=category.active)
            if category
            else None,
            tag=rule.tag,
            mentor=Person.model_validate(rule.mentor),
            active=rule.active,
            created_at=rule.created_at,
        )


class RoutingRuleIn(BaseModel):
    """A category, a tag, or both, and the mentor who gets matching tickets."""

    model_config = ConfigDict(extra="forbid")

    category_id: uuid.UUID | None = None
    tag: _text(30) | None = None
    mentor_user_id: uuid.UUID


class RoutingRulePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active: StrictBool | None = None
    position: Annotated[int, Field(ge=1, le=10_000)] | None = None

    @field_validator("active", "position")
    @classmethod
    def _not_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("This field cannot be empty.")
        return value


class TeamMemberOut(BaseModel):
    id: uuid.UUID
    name: str
    job_title: str | None
    mentor: Person | None


class TeamMentorChoice(BaseModel):
    id: uuid.UUID
    name: str
    job_title: str | None
    # Routing rules of a team lead may only send tickets to mentors of their own team.
    in_team: bool


class TeamLeadOut(BaseModel):
    """What a team lead manages, while the organisation allows it (slice 6.4)."""

    team: TeamOut
    members: list[TeamMemberOut]
    mentors: list[TeamMentorChoice]
    categories: list[CategoryOut]


# --- Audit log and configuration (slice 6.6) ----------------------------------------------------


class AuditActor(BaseModel):
    id: uuid.UUID
    name: str


class AuditEntryOut(BaseModel):
    """One entry. `facts` holds IDs and small values, never message text."""

    id: uuid.UUID
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    # The document's title, the person's name and so on; null for tickets and conversations.
    entity_name: str | None
    # Null for the system, or for a person whose account was removed.
    actor: AuditActor | None
    facts: dict[str, Any]
    created_at: datetime


class AuditFiltersOut(BaseModel):
    actions: list[str]
    entity_types: list[str]


class SecretStatus(BaseModel):
    name: str
    set: bool


class ConfigurationOut(BaseModel):
    """Read-only. Never a secret's value or a service address."""

    environment: str
    ai: dict[str, Any]
    file_storage: str = "local"
    # Whether email is set up (slice 7.7). Never the address of the mail server.
    email: bool = False
    secrets: list[SecretStatus]
    limits: dict[str, Any]
    settings: dict[str, Any]


# --- Privacy and retention (slice 6.7) ----------------------------------------------------------

RetentionDays = Annotated[int, Field(ge=0, le=3650)]


class PrivacyPolicyOut(BaseModel):
    """Days each kind of record is kept; 0 keeps it for ever."""

    conversation_days: int
    notification_days: int
    closed_ticket_days: int
    audit_days: int
    # Decision D17: off by default. When on, every opening is audited.
    admin_private_access: bool


class PrivacyPolicyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_days: RetentionDays | None = None
    notification_days: RetentionDays | None = None
    closed_ticket_days: RetentionDays | None = None
    # At least 90 days, so a change cannot wipe the trail of who changed it.
    audit_days: Annotated[int, Field(ge=0, le=3650)] | None = None
    admin_private_access: StrictBool | None = None

    @field_validator(
        "conversation_days",
        "notification_days",
        "closed_ticket_days",
        "audit_days",
        "admin_private_access",
    )
    @classmethod
    def _not_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("This field cannot be empty.")
        return value

    @field_validator("audit_days")
    @classmethod
    def _keep_some_audit(cls, value: int) -> int:
        if 0 < value < 90:
            raise ValueError("Keep the audit log for at least 90 days, or for ever (0).")
        return value


class RetentionCountsOut(BaseModel):
    """What the job removes or anonymises now, or would with `dry_run`."""

    dry_run: bool
    conversations: int
    notifications: int
    tickets: int
    audit_entries: int


class PrivateConversationOut(BaseModel):
    """A conversation opened by an administrator under the access policy. Read-only."""

    id: uuid.UUID
    title: str
    owner: Person
    created_at: datetime
    messages: list[dict[str, Any]]


# --- Analytics (slices 6.8 and 6.9). Definitions: docs/analytics.md -----------------------------


class PersonalAnalyticsOut(BaseModel):
    """Only the signed-in person's own records. `mentor` only for mentors."""

    employee: dict[str, Any]
    mentor: dict[str, Any] | None


class MeasureOut(BaseModel):
    """One §4.2 measure. `hidden` when it covers fewer than `min_group` records."""

    model_config = ConfigDict(extra="allow")

    key: str
    label: str
    unit: str
    value: float | int | None
    hidden: bool


class OrganisationAnalyticsOut(BaseModel):
    period: Literal["30d", "90d", "365d"]
    since: datetime
    # Null for the whole organisation.
    team: dict[str, Any] | None
    min_group: int
    measures: list[MeasureOut]
    weekly: list[dict[str, Any]]
    unresolved: dict[str, Any]
    articles: dict[str, Any]
    # Organisation-wide only: documents belong to no team.
    ingestion: dict[str, Any] | None
    ai_quality: list[dict[str, Any]]


# --- Search everything (slice 6.10) -------------------------------------------------------------


class SearchHit(BaseModel):
    id: str
    title: str
    detail: str
    href: str


class SearchGroup(BaseModel):
    kind: Literal["articles", "conversations", "tickets", "modules", "mentors"]
    label: str
    # Everything the person may open that matches, of which `items` are the first few.
    total: int
    items: list[SearchHit]


class SearchOut(BaseModel):
    query: str
    groups: list[SearchGroup]
    suggestions: list[str]
