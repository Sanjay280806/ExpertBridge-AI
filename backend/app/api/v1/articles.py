"""The knowledge base: articles that employees write for others, and their review (phase 4)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import Db, Paging, SignedIn, require
from app.core.permissions import Permission
from app.models import KnowledgeArticle
from app.schemas import (
    MAX_TAG_LENGTH,
    ArticleArchiveIn,
    ArticleFeedbackIn,
    ArticleFlagIn,
    ArticleFormOptions,
    ArticleIn,
    ArticleListItem,
    ArticleOut,
    ArticleReviewIn,
    ArticleSubmitIn,
    ArticleTopics,
    ArticleUpdate,
    ArticleVersionIn,
    ArticleVersionOut,
    CategoryCount,
    CategoryOut,
    CloseFlagsIn,
    PageOf,
    Person,
    RelatedDocument,
    TagCount,
    TeamOut,
)
from app.services import access, article_form, article_lists, article_quality, articles
from app.services.auth import CurrentUser

router = APIRouter(prefix="/knowledge/articles", tags=["articles"])
Writer = Annotated[CurrentUser, Depends(require(Permission.PROPOSE_ARTICLES))]
Reviewer = Annotated[CurrentUser, Depends(require(Permission.REVIEW_ARTICLES))]
Manager = Annotated[CurrentUser, Depends(require(Permission.MANAGE_KNOWLEDGE))]


def _out(db: Db, current: CurrentUser, article: KnowledgeArticle) -> ArticleOut:
    """The article with only what this reader may see of its ticket, documents and reviews."""
    sees_process = articles.sees_process(current, article)
    next_version = articles.next_version(db, current, article)
    own_flag = article_quality.own_flag(db, current.id, article)
    open_flags = article_quality.open_flags(db, article) if sees_process else []
    was_approved = article.published_at is not None
    ruled_out = {
        "new_version": next_version is not None,
        "flag": own_flag is not None,
        "close_flags": not open_flags,
    }
    return ArticleOut.build(
        article,
        actions=articles.allowed_actions(
            current, article, not_now=[action for action, is_out in ruled_out.items() if is_out]
        ),
        own_feedback=article_quality.own_rating(db, current.id, article),
        own_flag=own_flag,
        open_flags=open_flags,
        quality=article_quality.quality_of(db, article) if sees_process and was_approved else None,
        revises=articles.revised_article(db, current, article),
        next_version=next_version,
        ticket=articles.source_ticket(db, current, article),
        documents=article_form.related_documents(db, current, article),
        related=article_lists.related(db, current, article),
        reviews=articles.reviews_of(db, article) if sees_process else None,
    )


@router.get("")
def list_articles(
    db: Db,
    current: SignedIn,
    page: Paging,
    view: article_lists.View = "published",
    search: Annotated[str, Query(max_length=200)] = "",
    category_id: uuid.UUID | None = None,
    tag: Annotated[str, Query(max_length=MAX_TAG_LENGTH)] = "",
    sort: article_lists.Sort = "best",
) -> PageOf[ArticleListItem]:
    """The approved articles that you may open. With `view`, those that you wrote or own, in every
    status. For reviewers also the ones that wait for a decision and those that readers reported,
    the longest waiting first, and for knowledge managers the archived ones."""
    filters = article_lists.Filters(search, category_id, tag, sort)
    items, total = article_lists.find(db, current, view, filters, page.limit, page.offset)
    flags = article_quality.open_counts(db, [i.id for i in items]) if view == "reported" else {}
    return PageOf(
        items=[
            ArticleListItem.build(
                item, can_review=articles.can_review(current, item), open_flags=flags.get(item.id)
            )
            for item in items
        ],
        total=total,
    )


@router.post("", status_code=201)
def create_article(body: ArticleIn, db: Db, current: Writer) -> ArticleOut:
    """A draft. From a ticket: only by its mentor, once it is resolved or closed, and one per
    ticket."""
    return _out(db, current, articles.create(db, current, body))


@router.get("/topics")
def list_topics(db: Db, current: SignedIn) -> ArticleTopics:
    """The categories and the most used tags of the approved articles that you may open."""
    topics = article_lists.topics(db, current)
    return ArticleTopics(
        total=topics.total,
        categories=[
            CategoryCount(category=CategoryOut.model_validate(category), articles=number)
            for category, number in topics.categories
        ],
        tags=[TagCount(name=name, articles=number) for name, number in topics.tags],
    )


@router.get("/form-options")
def form_options(db: Db, _: Writer) -> ArticleFormOptions:
    """Choices for the article form. Documents are searched with `/documents`."""
    teams, roles = access.options(db)
    return ArticleFormOptions(
        categories=[CategoryOut.model_validate(item) for item in article_form.categories(db)],
        teams=[TeamOut.of(team) for team in teams],
        roles=roles,
        owners=[Person.model_validate(person) for person in article_form.possible_owners(db)],
    )


@router.get("/documents")
def find_documents(
    db: Db, current: Writer, page: Paging, search: Annotated[str, Query(max_length=200)] = ""
) -> PageOf[RelatedDocument]:
    """Documents that the writer may open, to relate them to an article."""
    items, total = article_form.find_documents(db, current, search, page.limit, page.offset)
    return PageOf(items=[RelatedDocument.model_validate(item) for item in items], total=total)


@router.get("/{article_id}")
def get_article(article_id: uuid.UUID, db: Db, current: SignedIn) -> ArticleOut:
    return _out(db, current, articles.get_visible(db, current, article_id))


@router.patch("/{article_id}")
def update_article(
    article_id: uuid.UUID, body: ArticleUpdate, db: Db, current: Writer
) -> ArticleOut:
    """Saves the whole form of a draft or rejected article that you wrote or own. It is then a
    draft again."""
    return _out(db, current, articles.update(db, current, article_id, body))


@router.get("/{article_id}/versions")
def list_versions(article_id: uuid.UUID, db: Db, current: SignedIn) -> list[ArticleVersionOut]:
    """The approved versions, newest first, with what changed in each. The texts are only for the
    author, the owner and reviewers."""
    versions, with_text = articles.versions_of(db, current, article_id)
    # Newest first: the first one is the live version.
    return [
        ArticleVersionOut.of(version, with_text=with_text, live=index == 0)
        for index, version in enumerate(versions)
    ]


@router.post("/{article_id}/versions", status_code=201)
def create_version(
    article_id: uuid.UUID, body: ArticleVersionIn, db: Db, current: Writer
) -> ArticleOut:
    """A new version of an approved article that you wrote or own. It is a draft with an ID of its
    own. The approved text stays in use until a reviewer approves the new one."""
    return _out(db, current, articles.create_version(db, current, article_id, body))


@router.post("/{article_id}/submit-review")
def submit_article(
    article_id: uuid.UUID, body: ArticleSubmitIn, db: Db, current: Writer
) -> ArticleOut:
    """Sends a draft that you wrote or own to the reviewers. Nobody can change it until they have
    decided."""
    article = articles.submit(db, current, article_id, body.seen_updated_at)
    return _out(db, current, article)


@router.post("/{article_id}/review")
def review_article(
    article_id: uuid.UUID, body: ArticleReviewIn, db: Db, current: Reviewer
) -> ArticleOut:
    """Approves an article that you did not write, own or change (decision D16), asks for changes,
    which makes it a draft again, or rejects it. Approving a new version returns the article that
    got its text."""
    article = articles.review(
        db, current, article_id, body.decision, body.comments, body.seen_updated_at
    )
    return _out(db, current, article)


@router.post("/{article_id}/retry-indexing")
def retry_indexing(article_id: uuid.UUID, db: Db, current: Reviewer) -> ArticleOut:
    """Prepares an approved article for the AI again, after that failed."""
    return _out(db, current, articles.retry_indexing(db, current, article_id))


@router.post("/{article_id}/feedback")
def rate_article(
    article_id: uuid.UUID, body: ArticleFeedbackIn, db: Db, current: SignedIn
) -> ArticleOut:
    """Helpful or not, for an approved article that you did not write. Rating again replaces it."""
    return _out(db, current, articles.rate(db, current, article_id, body.helpful, body.comment))


@router.post("/{article_id}/flag", status_code=201)
def flag_article(
    article_id: uuid.UUID, body: ArticleFlagIn, db: Db, current: SignedIn
) -> ArticleOut:
    """Reports an approved article as outdated or incorrect. Its owner and the reviewers see your
    comment, but not your name."""
    return _out(db, current, articles.flag(db, current, article_id, body.reason, body.comment))


@router.post("/{article_id}/close-flags")
def close_flags(article_id: uuid.UUID, body: CloseFlagsIn, db: Db, current: Reviewer) -> ArticleOut:
    """Closes reports that you have dealt with. Approving a new version or archiving the article
    closes all of them."""
    return _out(db, current, articles.close_flags(db, current, article_id, body.flag_ids))


@router.post("/{article_id}/archive")
def archive_article(
    article_id: uuid.UUID, body: ArticleArchiveIn, db: Db, current: Writer
) -> ArticleOut:
    """Takes an approved article out of use, for its author, its owner and knowledge managers.
    Readers and the AI lose it at once."""
    article = articles.archive(db, current, article_id, body.reason, body.seen_updated_at)
    return _out(db, current, article)


@router.post("/{article_id}/restore")
def restore_article(article_id: uuid.UUID, db: Db, current: Manager) -> ArticleOut:
    """Puts an archived article back into use for the same readers."""
    return _out(db, current, articles.restore(db, current, article_id))


@router.post("/{article_id}/views", status_code=204)
def count_view(article_id: uuid.UUID, db: Db, current: SignedIn) -> None:
    """Counts that a reader opened the article. Nothing is saved about who it was."""
    articles.count_view(db, current, article_id)
