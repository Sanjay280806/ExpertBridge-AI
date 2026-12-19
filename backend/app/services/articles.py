"""Knowledge articles: somebody writes one, often a mentor from a resolved ticket, and a reviewer
approves it, asks for changes or rejects it (phase 4, spec sections 7.9 and 10.2).

    draft → pending review → approved (then the worker prepares it for search)
                           → draft again at once, when the reviewer asks for changes (D4)
                           → rejected → draft again, once the author changes it

An approved article is changed with a new version (slice 4.4, decision D10): a draft of its own that
goes the same way. Readers and the AI keep the approved text until a reviewer approves the new one.

Readers rate an approved article, and report one that is outdated or incorrect (slice 4.6). It can
be archived: then only the people who look after it can open it, and the AI stops using it with the
next question. Restoring puts it back into use.

Only an approved article reaches other people and the AI, and only those it is shared with: the
whole organisation, teams, or a restricted group. Nobody decides on an article that they wrote, own
or changed, whatever their roles (decision D16). Whether the AI may use an article is decided in one
place: `usable_articles()` in app.services.rag.retrieval. The fields of the form are checked in
app.services.article_form, and lists of articles are in app.services.article_lists.
"""

import logging
import uuid
from collections.abc import Callable, Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

import sqlalchemy as sa
from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.errors import AppError, conflict, not_found, permission_denied
from app.core.permissions import Permission
from app.models import (
    KnowledgeAccessGrant,
    KnowledgeArticle,
    KnowledgeArticleReview,
    KnowledgeArticleVersion,
    Team,
    Ticket,
    User,
    utcnow,
)
from app.schemas import ArticleIn, ArticleUpdate, ArticleVersionIn
from app.services import access, article_form, article_notices, article_quality, audit
from app.services.auth import CurrentUser
from app.services.rag.retrieval import readable_articles, viewer_of
from app.services.tickets import service as tickets
from app.workers import queue

logger = logging.getLogger("app.articles")

Decision = Literal["approved", "rejected", "changes_requested"]
# Loads what ArticleSummary and ArticleOut show, without a query per article.
SHOWN = (
    joinedload(KnowledgeArticle.author),
    joinedload(KnowledgeArticle.owner),
    joinedload(KnowledgeArticle.approver),
    joinedload(KnowledgeArticle.category),
    selectinload(KnowledgeArticle.tags),
    selectinload(KnowledgeArticle.grants)
    .joinedload(KnowledgeAccessGrant.team)
    .joinedload(Team.department),
    selectinload(KnowledgeArticle.grants).joinedload(KnowledgeAccessGrant.role),
    selectinload(KnowledgeArticle.contributors),
)
_LABELS = {
    "draft": "a draft",
    "pending_review": "waiting for a reviewer",
    "approved": "approved",
    "rejected": "rejected",
    "archived": "archived",
}


# --- Who may see and do what -------------------------------------------------------------------


def is_own(current: CurrentUser) -> ColumnElement[bool]:
    """Articles that this person wrote or looks after."""
    return or_(
        KnowledgeArticle.author_user_id == current.id, KnowledgeArticle.owner_user_id == current.id
    )


def visible_to(current: CurrentUser) -> ColumnElement[bool]:
    """Own articles, and approved ones that are shared with this person.

    Reviewers also open everything that was sent to them: they must read it to decide, also an
    article for another team. Knowledge managers open what is or was in use, because they archive
    and restore it. Someone else's draft is never visible.
    """
    viewer = viewer_of(current.user, current.roles)
    rules = [
        is_own(current),
        and_(KnowledgeArticle.status == "approved", readable_articles(viewer)),
    ]
    if current.can(Permission.REVIEW_ARTICLES):
        rules.append(KnowledgeArticle.status.in_(("pending_review", "approved", "rejected")))
    if current.can(Permission.MANAGE_KNOWLEDGE):
        rules.append(KnowledgeArticle.status.in_(("approved", "archived")))
    return or_(*rules)


def _owns(current: CurrentUser, article: KnowledgeArticle) -> bool:
    return current.id in (article.author_user_id, article.owner_user_id)


def _may_write(current: CurrentUser, article: KnowledgeArticle) -> bool:
    return current.can(Permission.PROPOSE_ARTICLES) and _owns(current, article)


def _may_review(current: CurrentUser, article: KnowledgeArticle) -> bool:
    """Never your own article, also not for someone with both roles (decision D16). Nor one that you
    changed earlier: a reviewer could otherwise rewrite an article, pass it on and approve it."""
    return (
        current.can(Permission.REVIEW_ARTICLES)
        and not _owns(current, article)
        and all(person.id != current.id for person in article.contributors)
    )


def can_review(current: CurrentUser, article: KnowledgeArticle) -> bool:
    """For the list of waiting articles, which also holds those that only others may decide on."""
    return _is_possible(article, "review") and _may_review(current, article)


def _may_retry(current: CurrentUser, _: KnowledgeArticle) -> bool:
    return current.can(Permission.REVIEW_ARTICLES)


def _is_reader(current: CurrentUser, article: KnowledgeArticle) -> bool:
    """The author and the owner write a new version instead of rating or reporting their article."""
    return not _owns(current, article)


def _may_archive(current: CurrentUser, article: KnowledgeArticle) -> bool:
    return _may_write(current, article) or _may_restore(current, article)


def _may_restore(current: CurrentUser, _: KnowledgeArticle) -> bool:
    """Not the author: restoring brings a text back that a reviewer may have archived."""
    return current.can(Permission.MANAGE_KNOWLEDGE)


# Who may do each thing, and from which statuses. An approved article is never edited itself.
_RULES: dict[str, tuple[Callable[[CurrentUser, KnowledgeArticle], bool], frozenset[str]]] = {
    "edit": (_may_write, frozenset({"draft", "rejected"})),
    "submit": (_may_write, frozenset({"draft"})),
    "new_version": (_may_write, frozenset({"approved"})),
    "review": (_may_review, frozenset({"pending_review"})),
    "retry_indexing": (_may_retry, frozenset({"approved"})),
    "rate": (_is_reader, frozenset({"approved"})),
    "flag": (_is_reader, frozenset({"approved"})),
    "close_flags": (_may_review, frozenset({"approved"})),
    "archive": (_may_archive, frozenset({"approved"})),
    "restore": (_may_restore, frozenset({"archived"})),
}


def _is_possible(article: KnowledgeArticle, action: str) -> bool:
    if action == "retry_indexing" and article.index_status != "failed":
        return False
    if action == "submit" and article.changes_requested:
        return False  # the reviewer would only read the same text again
    return article.status in _RULES[action][1]


def allowed_actions(
    current: CurrentUser, article: KnowledgeArticle, *, not_now: Collection[str] = ()
) -> list[str]:
    """What the user may do now. The interface shows exactly these buttons. `not_now` are actions
    that something else rules out, such as a new version while there is one already."""
    return [
        action
        for action, (who, _) in _RULES.items()
        if action not in not_now and _is_possible(article, action) and who(current, article)
    ]


def _require(current: CurrentUser, article: KnowledgeArticle, action: str) -> None:
    """Not allowed for this person: 403. Allowed, but not in this status: a clear conflict."""
    if not _RULES[action][0](current, article):
        raise permission_denied()
    if _is_possible(article, action):
        return
    if action == "retry_indexing" and article.status == "approved":
        raise conflict("INDEXING_NOT_FAILED", "This article did not fail, so nothing is repeated.")
    if action == "submit" and (article.status == "rejected" or article.changes_requested):
        raise conflict("INVALID_ARTICLE_STATUS", "Change the article before you send it again.")
    label = _LABELS[article.status]
    raise conflict("INVALID_ARTICLE_STATUS", f"This article is {label}, so that is not possible.")


def _require_seen(article: KnowledgeArticle, seen_updated_at: datetime) -> None:
    """The author, the owner and reviewers can all have an article open. Nobody overwrites, sends or
    approves a text that they have not seen."""
    if article.updated_at != seen_updated_at:
        raise conflict(
            "ARTICLE_CHANGED", "This article has changed since you opened it. Read it again first."
        )


def get_visible(
    db: Session, current: CurrentUser, article_id: uuid.UUID, *, lock: bool = False
) -> KnowledgeArticle:
    """Articles the user may not open are 'not found', so their existence is not revealed."""
    query = select(KnowledgeArticle).where(KnowledgeArticle.id == article_id, visible_to(current))
    # Read again, also after a change: the worker changes the same row.
    query = query.execution_options(populate_existing=True)
    query = query.with_for_update(of=KnowledgeArticle) if lock else query.options(*SHOWN)
    article = db.scalar(query)
    if article is None:
        raise not_found("article")
    return article


def _saved(db: Session, article_id: uuid.UUID) -> KnowledgeArticle:
    """What was just saved, for the person who saved it. Not with `get_visible`: an owner who passes
    an article on can no longer open it, and "not found" would look as if nothing was saved."""
    return db.scalars(
        select(KnowledgeArticle)
        .where(KnowledgeArticle.id == article_id)
        .options(*SHOWN)
        .execution_options(populate_existing=True)
    ).one()


# --- Reading -----------------------------------------------------------------------------------


def sees_process(current: CurrentUser, article: KnowledgeArticle) -> bool:
    """The people who look after an article also see the decisions about it, what readers report,
    and whether the AI can find it: its author and owner, reviewers and knowledge managers."""
    looks_after = (Permission.REVIEW_ARTICLES, Permission.MANAGE_KNOWLEDGE)
    return _owns(current, article) or any(current.can(permission) for permission in looks_after)


def reviews_of(db: Session, article: KnowledgeArticle) -> list[KnowledgeArticleReview]:
    """Every decision on the article, newest first."""
    return list(
        db.scalars(
            select(KnowledgeArticleReview)
            .where(KnowledgeArticleReview.article_id == article.id)
            .options(joinedload(KnowledgeArticleReview.reviewer))
            .order_by(KnowledgeArticleReview.created_at.desc(), KnowledgeArticleReview.id)
        )
    )


def source_ticket(db: Session, current: CurrentUser, article: KnowledgeArticle) -> Ticket | None:
    """The ticket it was written from, only for someone who may open that ticket. A new version has
    none of its own."""
    first = article.revises_id or article.id
    ticket_id = select(KnowledgeArticle.source_ticket_id).where(KnowledgeArticle.id == first)
    return db.scalar(
        select(Ticket).where(Ticket.id == ticket_id.scalar_subquery(), tickets.visible_to(current))
    )


def revised_article(
    db: Session, current: CurrentUser, article: KnowledgeArticle
) -> KnowledgeArticle | None:
    """The approved article that a new version belongs to, if this person may open it."""
    if article.revises_id is None:
        return None
    return db.scalar(
        select(KnowledgeArticle).where(
            KnowledgeArticle.id == article.revises_id, visible_to(current)
        )
    )


def next_version(
    db: Session, current: CurrentUser, article: KnowledgeArticle
) -> KnowledgeArticle | None:
    """The new version of this article that nobody approved yet. Readers get no sign of it."""
    return db.scalar(
        select(KnowledgeArticle).where(
            KnowledgeArticle.revises_id == article.id, visible_to(current)
        )
    )


def versions_of(
    db: Session, current: CurrentUser, article_id: uuid.UUID
) -> tuple[list[KnowledgeArticleVersion], bool]:
    """Every approved version, newest first, and whether this person may read the earlier texts.

    Only people who write or review the article may: a text can have been replaced because it named
    a customer, or because it was wrong.
    """
    article = get_visible(db, current, article_id)
    versions = db.scalars(
        select(KnowledgeArticleVersion)
        .where(KnowledgeArticleVersion.article_id == article.id)
        .options(
            joinedload(KnowledgeArticleVersion.changed_by),
            joinedload(KnowledgeArticleVersion.approver),
        )
        .order_by(KnowledgeArticleVersion.version_number.desc())
    )
    return list(versions), sees_process(current, article)


@dataclass(frozen=True)
class OfTicket:
    """The article of a ticket, as far as one person may know about it."""

    exists: bool = False
    article: KnowledgeArticle | None = None  # if this person may open it
    # Otherwise the person to ask, only for the ticket's mentor. After a ticket was reopened and
    # solved by someone else, the new mentor can neither open the article nor write another one.
    ask: User | None = None


def of_ticket(db: Session, current: CurrentUser, ticket: Ticket) -> OfTicket:
    row = db.execute(
        select(KnowledgeArticle, visible_to(current))
        .where(KnowledgeArticle.source_ticket_id == ticket.id)
        .options(joinedload(KnowledgeArticle.owner))
    ).one_or_none()
    if row is None:
        return OfTicket()
    article, may_open = row
    if may_open:
        return OfTicket(exists=True, article=article)
    is_mentor = current.can(Permission.WORK_TICKETS) and ticket.assigned_to_user_id == current.id
    return OfTicket(exists=True, ask=article.owner if is_mentor else None)


# --- Writing -----------------------------------------------------------------------------------


def _record(db: Session, current: CurrentUser, article: KnowledgeArticle, step: str, /, **facts):
    """IDs and small facts only: the audit log never holds the text or a comment."""
    audit.record(db, f"article.{step}", "knowledge_article", article.id, current.id, **facts)


def create(db: Session, current: CurrentUser, form: ArticleIn) -> KnowledgeArticle:
    """A draft. From a ticket, only its mentor can write it, once the ticket is resolved.

    The ticket is locked, so two requests at once give one article and one clear conflict. The
    employee who asked gets no sign of the draft: the ticket itself does not change.
    """
    ticket = None
    if form.source_ticket_id is not None:
        ticket = tickets.lock_for_article(db, current, form.source_ticket_id)
        if of_ticket(db, current, ticket).exists:
            raise conflict("ARTICLE_EXISTS", "There is already an article from this ticket.")
    now = utcnow()
    article = KnowledgeArticle(
        title=form.title,
        summary=form.summary,
        body_markdown=form.body_markdown,
        author_user_id=current.id,
        owner_user_id=current.id,
        source_ticket_id=form.source_ticket_id,
        # The form starts with the ticket's category, so that one is accepted, also when closed.
        category_id=ticket.category_id if ticket else None,
        contributors=[current.user],
        changed_by_user_id=current.id,
        created_at=now,
        updated_at=now,
    )
    db.add(article)
    db.flush()
    article_form.fill(db, current, article, form)
    if article.owner_user_id != current.id:
        article_notices.passed_on(db, article, current.user)
    facts = {"ticket": str(ticket.id)} if ticket else {}
    _record(db, current, article, "created", **_responsibility(article), **facts)
    db.commit()
    return _saved(db, article.id)


def create_version(
    db: Session, current: CurrentUser, article_id: uuid.UUID, form: ArticleVersionIn
) -> KnowledgeArticle:
    """A draft that can replace the text of an approved article (decision D10).

    It starts as a copy, so what the form cannot offer stays as it is. The article is locked, so two
    requests at once give one new version and one clear conflict. The article itself is not changed.
    """
    article = get_visible(db, current, article_id, lock=True)
    _require(current, article, "new_version")
    _require_seen(article, form.seen_updated_at)
    owner = db.scalar(
        select(User)
        .join(KnowledgeArticle, KnowledgeArticle.owner_user_id == User.id)
        .where(KnowledgeArticle.revises_id == article.id)
    )
    if owner is not None:
        raise conflict(
            "VERSION_EXISTS",
            f"There is already a new version of this article. {owner.name} looks after it.",
        )
    now = utcnow()
    people = {person.id: person for person in (*article.contributors, current.user)}
    version = KnowledgeArticle(
        title=form.title,
        summary=form.summary,
        body_markdown=form.body_markdown,
        author_user_id=article.author_user_id,
        owner_user_id=article.owner_user_id,
        category_id=article.category_id,
        contributors=list(people.values()),
        changed_by_user_id=current.id,
        current_version=article.current_version + 1,
        revises_id=article.id,
        change_summary=form.change_summary,
        created_at=now,
        updated_at=now,
    )
    db.add(version)
    db.flush()
    access.copy(db, article, version)
    article_form.copy_documents(db, article, version)
    db.flush()
    article_form.fill(db, current, version, form, shown=form.seen_source_ids)
    if version.owner_user_id != article.owner_user_id:
        article_notices.passed_on(db, version, current.user)
    _record(
        db,
        current,
        version,
        "version_created",
        article=str(article.id),
        version=version.current_version,
        **_responsibility(version),
    )
    db.commit()
    return _saved(db, version.id)


def _responsibility(article: KnowledgeArticle) -> dict[str, str]:
    """Who looks after the article and how widely it is shared, for the audit log."""
    return {"owner": str(article.owner_user_id), "scope": article.access_scope}


def update(
    db: Session, current: CurrentUser, article_id: uuid.UUID, form: ArticleUpdate
) -> KnowledgeArticle:
    """Saves the whole form. A rejected article becomes a draft again and keeps its reviews."""
    article = get_visible(db, current, article_id, lock=True)
    _require(current, article, "edit")
    _require_seen(article, form.seen_updated_at)
    if article.revises_id is not None:
        if form.change_summary is None:
            message = "Say in a few words what is different in this version."
            details = [{"field": "change_summary", "message": message}]
            raise AppError(422, "CHANGE_SUMMARY_REQUIRED", message, details)
        article.change_summary = form.change_summary
    owner_id = article.owner_user_id
    article_form.fill(db, current, article, form, shown=form.seen_source_ids)
    article.changed_by_user_id = current.id
    if article.owner_user_id != owner_id:
        article_notices.passed_on(db, article, current.user)
    if all(person.id != current.id for person in article.contributors):
        article.contributors.append(current.user)
    old, article.status = article.status, "draft"
    article.changes_requested = False
    article.updated_at = utcnow()
    _record(db, current, article, "updated", old=old, new="draft", **_responsibility(article))
    db.commit()
    return _saved(db, article_id)


def _require_finished_ticket(db: Session, article: KnowledgeArticle) -> None:
    """A reopened ticket often means that the solution did not work. Nobody else would notice: a
    reviewer cannot open the ticket. It is locked, so it cannot be reopened at the same moment."""
    if article.source_ticket_id is None:
        return
    status = db.scalar(
        select(Ticket.status)
        .where(Ticket.id == article.source_ticket_id)
        .with_for_update(read=True)
    )
    if status not in (None, "resolved", "closed"):
        raise conflict(
            "TICKET_REOPENED",
            "The ticket behind this article was reopened, so its solution may have changed. "
            "Wait until the ticket is resolved again.",
        )


def submit(
    db: Session, current: CurrentUser, article_id: uuid.UUID, seen_updated_at: datetime
) -> KnowledgeArticle:
    article = get_visible(db, current, article_id, lock=True)
    _require(current, article, "submit")
    _require_seen(article, seen_updated_at)
    _require_finished_ticket(db, article)
    if article.revises_id is not None:
        _approved_article_of(db, article)
    article.status = "pending_review"
    article.updated_at = utcnow()
    _record(db, current, article, "submitted", version=article.current_version)
    article_notices.submitted(db, article, current.user)
    db.commit()
    return _saved(db, article_id)


# --- Reviewing ---------------------------------------------------------------------------------


def review(
    db: Session,
    current: CurrentUser,
    article_id: uuid.UUID,
    decision: Decision,
    comments: str | None,
    seen_updated_at: datetime,
) -> KnowledgeArticle:
    """The row is locked, so when two reviewers decide at once only the first one succeeds.

    An article that needs changes is a draft again (D4). Nobody else's draft is visible, so the
    reviewer can open it again once it is sent again.
    """
    article = get_visible(db, current, article_id, lock=True)
    _require(current, article, "review")
    _require_seen(article, seen_updated_at)
    change_summary = article.change_summary
    if decision == "approved":  # rejecting stays possible
        _require_finished_ticket(db, article)
        if article.revises_id is not None:
            article = _put_into_use(db, article)
    now = utcnow()
    record = KnowledgeArticleReview(
        article_id=article.id,
        article_version=article.current_version,
        reviewer_user_id=current.id,
        decision=decision,
        comments=comments,
        created_at=now,
    )
    db.add(record)
    article.changes_requested = decision == "changes_requested"
    article.status = "draft" if article.changes_requested else decision
    article.updated_at = now
    if decision == "approved":
        article.approved_by = current.id
        article.published_at = now
        article.index_status = "pending"
        db.add(
            KnowledgeArticleVersion(
                article_id=article.id,
                version_number=article.current_version,
                title=article.title,
                summary=article.summary,
                body_markdown=article.body_markdown,
                change_summary=change_summary,
                changed_by_user_id=article.changed_by_user_id,
                approved_by=current.id,
                created_at=now,
            )
        )
        # What readers reported is about an earlier text.
        article_quality.close_flags(db, current.id, article)
    db.flush()
    _record(
        db,
        current,
        article,
        decision,
        review=str(record.id),
        version=article.current_version,
        scope=article.access_scope,
    )
    article_notices.reviewed(db, article, current.user, decision)
    db.commit()
    if decision == "approved":
        _queue(db, article)
    return _saved(db, article.id)


def _approved_article_of(db: Session, draft: KnowledgeArticle) -> KnowledgeArticle:
    """The article that a new version belongs to. Locked, so nobody archives it meanwhile."""
    article = db.scalars(
        select(KnowledgeArticle)
        .where(KnowledgeArticle.id == draft.revises_id)
        .with_for_update(of=KnowledgeArticle)
        .execution_options(populate_existing=True)
    ).one()
    if article.status != "approved":
        raise conflict(
            "ARTICLE_ARCHIVED",
            "The article was archived, so a new version of it cannot be used. It has to be "
            "restored first.",
        )
    return article


def _put_into_use(db: Session, draft: KnowledgeArticle) -> KnowledgeArticle:
    """Copies an approved new version into its article and deletes the draft. The article keeps its
    ID, so links, citations and earlier decisions still belong to it.

    The AI uses the article again once the worker has prepared the new text, never the old one.
    """
    article = _approved_article_of(db, draft)
    article.title = draft.title
    article.summary = draft.summary
    article.body_markdown = draft.body_markdown
    article.category_id = draft.category_id
    article.owner_user_id = draft.owner_user_id
    article.changed_by_user_id = draft.changed_by_user_id
    article.current_version = draft.current_version
    article.tags = list(draft.tags)
    people = {person.id: person for person in (*article.contributors, *draft.contributors)}
    article.contributors = list(people.values())
    access.copy(db, draft, article)
    article_form.copy_documents(db, draft, article)
    db.flush()
    db.execute(
        sa.update(KnowledgeArticleReview)
        .where(KnowledgeArticleReview.article_id == draft.id)
        .values(article_id=article.id)
    )
    article_notices.lead_to(db, draft.id, article.id)
    db.execute(
        sa.delete(KnowledgeArticle)
        .where(KnowledgeArticle.id == draft.id)
        .execution_options(synchronize_session=False)
    )
    db.expunge(draft)
    return article


def retry_indexing(db: Session, current: CurrentUser, article_id: uuid.UUID) -> KnowledgeArticle:
    """After a failure. The article stays approved and readable the whole time."""
    article = get_visible(db, current, article_id, lock=True)
    _require(current, article, "retry_indexing")
    article.index_status = "pending"
    _record(db, current, article, "indexing_retried")
    db.commit()
    _queue(db, article)
    return _saved(db, article_id)


# --- Keeping approved articles accurate --------------------------------------------------------


def rate(
    db: Session, current: CurrentUser, article_id: uuid.UUID, helpful: bool, comment: str | None
) -> KnowledgeArticle:
    article = get_visible(db, current, article_id)
    _require(current, article, "rate")
    article_quality.rate(db, current.id, article, helpful, comment)
    db.commit()
    return _saved(db, article_id)


def flag(
    db: Session, current: CurrentUser, article_id: uuid.UUID, reason: str, comment: str
) -> KnowledgeArticle:
    """A reader reports the article. Reviewers find it in their list, and its owner is told."""
    article = get_visible(db, current, article_id, lock=True)
    _require(current, article, "flag")
    if article_quality.own_flag(db, current.id, article):
        raise conflict("ALREADY_REPORTED", "You have already reported this article.")
    item = article_quality.flag(db, current.id, article, reason, comment)
    _record(db, current, article, "flagged", flag=str(item.id), reason=reason)
    article_notices.flagged(db, article, current.user, reason)
    db.commit()
    return _saved(db, article_id)


def close_flags(
    db: Session, current: CurrentUser, article_id: uuid.UUID, flag_ids: Collection[uuid.UUID]
) -> KnowledgeArticle:
    """Only the reports that the reviewer has read. One that came in since stays open."""
    article = get_visible(db, current, article_id, lock=True)
    _require(current, article, "close_flags")
    if closed := article_quality.close_flags(db, current.id, article, only=flag_ids):
        _record(db, current, article, "flags_closed", number=closed)
    db.commit()
    return _saved(db, article_id)


def count_view(db: Session, current: CurrentUser, article_id: uuid.UUID) -> None:
    """Somebody opened the page. The people who wrote the article are not counted."""
    article = get_visible(db, current, article_id)
    if article.status == "approved" and _is_reader(current, article):
        article_quality.record_view(db, article)
    db.commit()


def archive(
    db: Session,
    current: CurrentUser,
    article_id: uuid.UUID,
    reason: str,
    seen_updated_at: datetime,
) -> KnowledgeArticle:
    """Takes an approved article out of use. The AI checks the status with every question, so it
    stops using the article at once. Nothing is deleted."""
    article = get_visible(db, current, article_id, lock=True)
    _require(current, article, "archive")
    _require_seen(article, seen_updated_at)
    article.status = "archived"
    article_quality.close_flags(db, current.id, article)
    # Its chunks and vectors go too (slice 6.7); restoring prepares it for the AI again.
    from app.services.privacy import remove_from_search

    remove_from_search(db, article.id)
    return _decided(db, current, article, "archived", reason)


def restore(db: Session, current: CurrentUser, article_id: uuid.UUID) -> KnowledgeArticle:
    """Puts an archived article back into use for the same people. It is prepared for the AI again,
    because the search model can have changed since."""
    article = get_visible(db, current, article_id, lock=True)
    _require(current, article, "restore")
    article.status = "approved"
    article.index_status = "pending"
    _decided(db, current, article, "restored", None)
    _queue(db, article)
    return _saved(db, article_id)


def _decided(
    db: Session, current: CurrentUser, article: KnowledgeArticle, decision: str, reason: str | None
) -> KnowledgeArticle:
    now = utcnow()
    db.add(
        KnowledgeArticleReview(
            article_id=article.id,
            article_version=article.current_version,
            reviewer_user_id=current.id,
            decision=decision,
            comments=reason,
            created_at=now,
        )
    )
    article.updated_at = now
    _record(db, current, article, decision, version=article.current_version)
    article_notices.reviewed(db, article, current.user, decision)
    db.commit()
    return _saved(db, article.id)


def _queue(db: Session, article: KnowledgeArticle) -> None:
    """The approval counts in any case. Without the queue, a reviewer can try again later."""
    try:
        queue.enqueue_article(article.id)
    except queue.QueueUnavailable:
        logger.warning("Could not queue article", extra={"article_id": str(article.id)})
        article.index_status = "failed"
        db.commit()
