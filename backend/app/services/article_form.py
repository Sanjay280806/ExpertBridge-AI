"""The form of an article (slice 4.2): what can be chosen, and the checks when it is saved.

Who may save it, and when, is decided in app.services.articles.
"""

import re
import uuid
from collections.abc import Collection

from sqlalchemy import Select, delete, func, literal, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import Permission
from app.models import (
    Category,
    KnowledgeArticle,
    KnowledgeSource,
    User,
    article_related_sources,
)
from app.schemas import ArticleForm
from app.services import access, people, tags
from app.services.auth import CurrentUser
from app.services.rag.retrieval import usable_sources, viewer_of

MAX_RELATED_DOCUMENTS = 10


def _refused(field: str, code: str, message: str) -> AppError:
    return AppError(422, code, message, [{"field": field, "message": message}])


# --- What can be chosen ------------------------------------------------------------------------


def _writers() -> Select[tuple[User]]:
    """Everyone who may write articles can look after one."""
    return people.who_may(Permission.PROPOSE_ARTICLES)


def possible_owners(db: Session) -> list[User]:
    return list(db.scalars(_writers().order_by(User.name, User.id)))


def categories(db: Session) -> list[Category]:
    return list(db.scalars(select(Category).where(Category.active).order_by(Category.name)))


def documents_for(current: CurrentUser) -> Select[tuple[KnowledgeSource]]:
    """The documents that this person may open. Nobody learns about others from an article."""
    return select(KnowledgeSource).where(usable_sources(viewer_of(current.user, current.roles)))


def find_documents(
    db: Session, current: CurrentUser, search: str, limit: int, offset: int
) -> tuple[list[KnowledgeSource], int]:
    """Documents that the writer can relate to an article, by title."""
    query = documents_for(current)
    if text := search.replace("\x00", "").strip():  # PostgreSQL cannot read that character
        pattern = "%" + re.sub(r"([\\%_])", r"\\\1", text) + "%"
        query = query.where(KnowledgeSource.title.ilike(pattern, escape="\\"))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = query.order_by(KnowledgeSource.title, KnowledgeSource.id).limit(limit).offset(offset)
    return list(db.scalars(items)), total


def related_documents(
    db: Session, current: CurrentUser, article: KnowledgeArticle
) -> list[KnowledgeSource]:
    """The related documents that this reader may open too."""
    link = article_related_sources.c
    return list(
        db.scalars(
            documents_for(current)
            .join(article_related_sources, link.knowledge_source_id == KnowledgeSource.id)
            .where(link.article_id == article.id)
            .order_by(KnowledgeSource.title, KnowledgeSource.id)
        )
    )


# --- Saving the form ---------------------------------------------------------------------------


def fill(
    db: Session,
    current: CurrentUser,
    article: KnowledgeArticle,
    form: ArticleForm,
    shown: Collection[uuid.UUID] = (),
) -> None:
    """Checks every choice and puts the form into a saved article. The caller commits.

    A choice that the article has already is kept, also when it is no longer offered, such as a
    category that was closed. Otherwise the text could not be saved any more. `shown` are the
    related documents that the form started with.
    """
    _check_category(db, article, form.category_id)
    owner_id = _checked_owner(db, article, form.owner_user_id)
    documents = _checked_documents(db, current, article, set(form.related_source_ids), shown)
    chosen = form.access
    if not access.is_shared_like(article, chosen.scope, chosen.team_ids, chosen.roles):
        access.share(db, article, chosen.scope, chosen.team_ids, chosen.roles, current.id)
    article.title = form.title
    article.summary = form.summary
    article.body_markdown = form.body_markdown
    article.category_id = form.category_id
    article.owner_user_id = owner_id
    article.related_sources = documents
    article.tags = tags.named(db, form.tags)


def _check_category(db: Session, article: KnowledgeArticle, category_id: uuid.UUID | None) -> None:
    if category_id in (None, article.category_id):
        return
    category = db.get(Category, category_id)
    if category is None or not category.active:
        raise _refused("category_id", "UNKNOWN_CATEGORY", "Choose one of the listed categories.")


def _checked_owner(db: Session, article: KnowledgeArticle, owner_id: uuid.UUID | None) -> uuid.UUID:
    owner_id = owner_id or article.author_user_id
    if owner_id == article.owner_user_id:
        return owner_id
    if db.scalar(_writers().where(User.id == owner_id)) is None:
        raise _refused("owner_user_id", "UNKNOWN_OWNER", "Choose one of the listed people.")
    return owner_id


def _checked_documents(
    db: Session,
    current: CurrentUser,
    article: KnowledgeArticle,
    chosen: set[uuid.UUID],
    shown: Collection[uuid.UUID],
) -> list[KnowledgeSource]:
    """The chosen documents, and those on the article that the form did not show: the writer may not
    open them, or they were out of use. Saving the form must not remove those without a word.

    Approving a new version of a document moves its links (`knowledge.approve`). Both lock the
    documents first and then the links, so neither of them works with what the other one changes.
    """
    open_to_writer = set(
        db.scalars(
            documents_for(current)
            .with_only_columns(KnowledgeSource.id)
            .where(KnowledgeSource.id.in_(chosen))
            .order_by(KnowledgeSource.id)
            .with_for_update(read=True, of=KnowledgeSource)
        )
    )
    link = article_related_sources.c
    links = select(link.knowledge_source_id).where(link.article_id == article.id)
    before = set(db.scalars(links.with_for_update()))
    # Several people can add up to the limit, each without seeing the documents of the others. Who
    # sees them all can still save, but not add more.
    if len(chosen) > MAX_RELATED_DOCUMENTS and chosen - before:
        raise _refused(
            "related_source_ids",
            "TOO_MANY_DOCUMENTS",
            f"Choose at most {MAX_RELATED_DOCUMENTS} documents.",
        )
    if chosen - open_to_writer - before:
        # The same for a document that does not exist and for one that is not open to the writer. It
        # can also have been withdrawn or replaced while the form was open.
        raise _refused(
            "related_source_ids",
            "UNKNOWN_DOCUMENT",
            "One of these documents is not available to you any more. Remove it, or choose again "
            "from the list.",
        )
    kept = chosen | (before - _with_newer_versions(db, shown))
    return list(db.scalars(select(KnowledgeSource).where(KnowledgeSource.id.in_(kept))))


def copy_documents(db: Session, source: KnowledgeArticle, target: KnowledgeArticle) -> None:
    """Gives a saved article the related documents of another one, instead of its own.

    Locked in the same order as in `_checked_documents`. The links are read after that, so a new
    version of a document that is approved at the same moment is not missed.
    """
    link = article_related_sources.c
    of_source = select(link.knowledge_source_id).where(link.article_id == source.id)
    db.execute(
        select(KnowledgeSource.id)
        .where(KnowledgeSource.id.in_(of_source))
        .order_by(KnowledgeSource.id)
        .with_for_update(read=True, of=KnowledgeSource)
    )
    db.execute(delete(article_related_sources).where(link.article_id == target.id))
    db.execute(
        article_related_sources.insert().from_select(
            ["article_id", "knowledge_source_id"],
            of_source.with_only_columns(literal(target.id), link.knowledge_source_id),
        )
    )
    db.expire(target, ["related_sources"])


def _with_newer_versions(db: Session, ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    """These documents and every version that came after them."""
    found, latest = set(ids), set(ids)
    while latest:
        newer = select(KnowledgeSource.id).where(KnowledgeSource.replaces_source_id.in_(latest))
        latest = set(db.scalars(newer)) - found
        found |= latest
    return found
