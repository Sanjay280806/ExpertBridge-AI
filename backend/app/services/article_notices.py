"""Who is told about an article, and in which words (slices 4.3 and 4.6, spec section 7.12).

Each function is called in the transaction of the change, so a change and its notifications are
always saved together or not at all. A notification names the article and who did what. It never
holds a comment, because it stays readable after access to the article ends.
"""

import uuid
from collections.abc import Iterable

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.permissions import Permission
from app.models import KnowledgeArticle, Notification, User
from app.services import notifications, people

# The title, and the verb for what was decided.
_OUTCOMES = {
    "approved": ("Your article was approved", "approved"),
    "changes_requested": ("Your article needs changes", "asked for changes to"),
    "rejected": ("Your article was rejected", "rejected"),
    "archived": ("Your article was archived", "archived"),
    "restored": ("Your article is in use again", "restored"),
}


def _tell(
    db: Session,
    article: KnowledgeArticle,
    actor: User,
    recipients: Iterable[uuid.UUID],
    type_: str,
    title: str,
    what: str,
) -> None:
    notifications.create(
        db,
        actor_id=actor.id,
        recipients=recipients,
        type_=type_,
        title=title,
        body=f"{actor.name} {what} “{article.title}”.",
        target_type="article",
        target_id=article.id,
    )


def lead_to(db: Session, draft_id: uuid.UUID, article_id: uuid.UUID) -> None:
    """Earlier notifications about a new version open its article, once the version is approved."""
    db.execute(
        update(Notification)
        .where(Notification.target_type == "article", Notification.target_id == draft_id)
        .values(target_id=article_id)
    )


def _reviewers_of(db: Session, article: KnowledgeArticle) -> list[uuid.UUID]:
    """Every reviewer who may decide on it, so nobody who wrote, owns or changed it (D16)."""
    involved = {person.id for person in article.contributors}
    involved |= {article.author_user_id, article.owner_user_id}
    reviewers = people.who_may(Permission.REVIEW_ARTICLES).where(User.id.not_in(involved))
    return list(db.scalars(reviewers.with_only_columns(User.id)))


def submitted(db: Session, article: KnowledgeArticle, actor: User) -> None:
    _tell(
        db,
        article,
        actor,
        _reviewers_of(db, article),
        "article_submitted",
        "An article waits for a review",
        "sent",
    )


def reviewed(db: Session, article: KnowledgeArticle, actor: User, decision: str) -> None:
    title, verb = _OUTCOMES[decision]
    writers = (article.author_user_id, article.owner_user_id)
    _tell(db, article, actor, writers, "article_reviewed", title, verb)


def flagged(db: Session, article: KnowledgeArticle, reader: User, reason: str) -> None:
    """The owner, who can write a new version, and the reviewers. The reader is not named."""
    notifications.create(
        db,
        actor_id=reader.id,
        recipients=[article.owner_user_id, *_reviewers_of(db, article)],
        type_="article_flagged",
        title="An article was reported",
        body=f"A reader reported “{article.title}” as {reason}.",
        target_type="article",
        target_id=article.id,
    )


def passed_on(db: Session, article: KnowledgeArticle, actor: User) -> None:
    """The new owner, who has not seen the article before."""
    _tell(
        db,
        article,
        actor,
        [article.owner_user_id],
        "article_assigned",
        "An article was given to you",
        "made you the owner of",
    )
