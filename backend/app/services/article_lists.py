"""Lists of articles (slice 4.5, spec sections 7.9 and 7.13): the knowledge base, which everybody
can browse and search, a person's own articles, and for the people who look after the knowledge
base those that wait for a review, that readers reported, or that are archived.

The knowledge base holds the approved articles that a person may open. Search results, counts, tags
and related articles all start from `is_published_to`, so none of them gives a sign of a draft, of a
waiting article or of one for another team.
"""

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import ColumnElement, and_, case, false, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import permission_denied
from app.core.permissions import Permission
from app.models import Category, KnowledgeArticle, Tag, article_tags
from app.services import article_quality, articles
from app.services.auth import CurrentUser

View = Literal["published", "mine", "review", "reported", "archived"]
Sort = Literal["best", "newest", "title"]
_NEEDS: dict[str, Permission] = {
    "review": Permission.REVIEW_ARTICLES,
    "reported": Permission.REVIEW_ARTICLES,
    "archived": Permission.MANAGE_KNOWLEDGE,
}
_MAX_TAGS = 20
_MAX_RELATED = 5


@dataclass(frozen=True)
class Filters:
    search: str = ""
    category_id: uuid.UUID | None = None
    tag: str = ""
    # "best": the best match of a search first. Without a search, the usual order of the list.
    sort: Sort = "best"


def is_published_to(current: CurrentUser) -> ColumnElement[bool]:
    """Approved, and open to this person. Reviewers look after all articles, so they find all."""
    return and_(KnowledgeArticle.status == "approved", articles.visible_to(current))


def find(
    db: Session, current: CurrentUser, view: View, filters: Filters, limit: int, offset: int
) -> tuple[list[KnowledgeArticle], int]:
    """One page of a list, and how many articles it has in all."""
    if view in _NEEDS and not current.can(_NEEDS[view]):
        raise permission_denied()
    if view == "published":
        rules, order = [is_published_to(current)], [KnowledgeArticle.published_at.desc()]
    elif view == "mine":
        rules, order = [articles.is_own(current)], [KnowledgeArticle.updated_at.desc()]
    elif view == "review":
        # Nobody can change an article while it waits, so this is when it was sent.
        rules = [KnowledgeArticle.status == "pending_review"]
        order = [KnowledgeArticle.updated_at.asc()]
    elif view == "reported":
        rules, order = [article_quality.is_flagged()], [article_quality.first_flagged().asc()]
    else:
        rules, order = [KnowledgeArticle.status == "archived"], [KnowledgeArticle.updated_at.desc()]
    if filters.category_id is not None:
        rules.append(KnowledgeArticle.category_id == filters.category_id)
    if tag := _readable(filters.tag):
        rules.append(_has_tag(tag))
    if text := _readable(filters.search):
        # Finds the words in any form ("deploys" for "deploying"), a part of the title while
        # somebody is still typing, and a whole tag.
        words = func.websearch_to_tsquery("english", text)
        has_words = KnowledgeArticle.search_vector.op("@@")(words)
        in_title = KnowledgeArticle.title.icontains(text, autoescape=True)
        rules.append(or_(has_words, in_title, _has_tag(text)))
        if filters.sort == "best":
            rank = func.ts_rank_cd(KnowledgeArticle.search_vector, words)
            order = [in_title.desc(), rank.desc(), *order]
    if filters.sort == "newest":
        order = [func.coalesce(KnowledgeArticle.published_at, KnowledgeArticle.updated_at).desc()]
    elif filters.sort == "title":
        order = [func.lower(KnowledgeArticle.title)]
    total = db.scalar(select(func.count()).select_from(KnowledgeArticle).where(*rules)) or 0
    items = db.scalars(
        select(KnowledgeArticle)
        .where(*rules)
        .options(*articles.SHOWN)
        .order_by(*order, KnowledgeArticle.id)
        .limit(limit)
        .offset(offset)
    )
    return list(items), total


def _readable(text: str) -> str:
    """In one line, and without the character that PostgreSQL cannot read."""
    return " ".join(text.replace("\x00", "").split())


def _has_tag(name: str) -> ColumnElement[bool]:
    return KnowledgeArticle.tags.any(Tag.name == name.lower())


@dataclass(frozen=True)
class Topics:
    """What the knowledge base holds for one person, each with the number of articles."""

    total: int
    categories: list[tuple[Category, int]]  # by name
    tags: list[tuple[str, int]]  # the most used first


def topics(db: Session, current: CurrentUser) -> Topics:
    published, count = is_published_to(current), func.count()
    categories = db.execute(
        select(Category, count)
        .join(KnowledgeArticle, KnowledgeArticle.category_id == Category.id)
        .where(published)
        .group_by(Category.id)
        .order_by(Category.name)
    )
    tags = db.execute(
        select(Tag.name, count)
        .join(article_tags, article_tags.c.tag_id == Tag.id)
        .join(KnowledgeArticle, KnowledgeArticle.id == article_tags.c.article_id)
        .where(published)
        .group_by(Tag.name)
        .order_by(count.desc(), Tag.name)
        .limit(_MAX_TAGS)
    )
    return Topics(
        total=db.scalar(select(count).select_from(KnowledgeArticle).where(published)) or 0,
        categories=[(category, number) for category, number in categories],
        tags=[(name, number) for name, number in tags],
    )


def related(db: Session, current: CurrentUser, article: KnowledgeArticle) -> list[KnowledgeArticle]:
    """Other articles of the knowledge base with the same tags or category, the closest first."""
    shared_tags = (
        select(func.count())
        .select_from(article_tags)
        .where(
            article_tags.c.article_id == KnowledgeArticle.id,
            article_tags.c.tag_id.in_([tag.id for tag in article.tags]),
        )
        .scalar_subquery()
    )
    same_category = (
        KnowledgeArticle.category_id == article.category_id if article.category_id else false()
    )
    itself = [id_ for id_ in (article.id, article.revises_id) if id_]
    return list(
        db.scalars(
            select(KnowledgeArticle)
            .where(
                is_published_to(current),
                KnowledgeArticle.id.not_in(itself),
                or_(same_category, shared_tags > 0),
            )
            .order_by(
                shared_tags.desc(),
                case((same_category, 0), else_=1),
                KnowledgeArticle.published_at.desc(),
                KnowledgeArticle.id,
            )
            .limit(_MAX_RELATED)
        )
    )
