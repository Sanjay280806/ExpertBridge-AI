"""Search everything (slice 6.10, spec §7.13).

One search box for articles, your own conversations, tickets you may open, learning modules and
mentors. Each group uses the same access rule as that feature's own page, so results, counts and
suggestions only ever contain what the person may open.
"""

from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Permission
from app.models import Ticket
from app.services import article_lists, conversations, mentoring
from app.services.auth import CurrentUser
from app.services.learning import service as learning
from app.services.tickets import service as tickets

PER_GROUP = 5
MIN_LENGTH = 2


@dataclass
class Hit:
    id: str
    title: str
    detail: str
    href: str


@dataclass
class Group:
    kind: str
    label: str
    total: int
    items: list[Hit] = field(default_factory=list)


def everything(db: Session, current: CurrentUser, query: str) -> tuple[list[Group], list[str]]:
    text = " ".join(query.split())
    if len(text) < MIN_LENGTH:
        return [], []
    groups = [
        _articles(db, current, text),
        _conversations(db, current, text),
        _tickets(db, current, text),
        _modules(db, current, text),
    ]
    if current.can(Permission.REQUEST_MENTOR):
        groups.append(_mentors(db, text))
    # Suggestions come from the results above, so they hold nothing the person may not open.
    folded = text.casefold()
    suggestions = sorted(
        {hit.title for group in groups for hit in group.items if folded in hit.title.casefold()},
        key=lambda title: (not title.casefold().startswith(folded), len(title)),
    )[:5]
    return groups, suggestions


def _articles(db: Session, current: CurrentUser, text: str) -> Group:
    items, total = article_lists.find(
        db, current, "published", article_lists.Filters(search=text), PER_GROUP, 0
    )
    return Group(
        "articles",
        "Articles",
        total,
        [Hit(str(a.id), a.title, a.summary[:160], f"/articles/{a.id}") for a in items],
    )


def _conversations(db: Session, current: CurrentUser, text: str) -> Group:
    found: list = []
    total = 0
    for status in ("active", "archived"):
        items, count = conversations.list_owned(
            db, current, PER_GROUP, 0, status=status, search=text
        )
        found += items
        total += count
    found = sorted(found, key=lambda c: c.updated_at, reverse=True)[:PER_GROUP]
    return Group(
        "conversations",
        "Your conversations",
        total,
        [
            Hit(
                str(c.id),
                c.title,
                "Archived" if c.status == "archived" else "",
                f"/assistant/{c.id}",
            )
            for c in found
        ],
    )


def _tickets(db: Session, current: CurrentUser, text: str) -> Group:
    rule = tickets.visible_to(current) & tickets.Filters(search=text).rule()
    total = db.scalar(select(func.count()).select_from(Ticket).where(rule)) or 0
    items = db.scalars(
        select(Ticket).where(rule).order_by(Ticket.updated_at.desc(), Ticket.id).limit(PER_GROUP)
    )
    return Group(
        "tickets",
        "Tickets",
        total,
        [
            Hit(
                str(t.id),
                t.title,
                f"{t.ticket_number} · {t.status.replace('_', ' ')}",
                f"/tickets/{t.id}",
            )
            for t in items
        ],
    )


def _modules(db: Session, current: CurrentUser, text: str) -> Group:
    found = learning.list_modules(db, current, search=text)
    return Group(
        "modules",
        "Learning modules",
        len(found),
        [
            Hit(
                str(view.module.id),
                view.module.title,
                view.module.skill.name,
                f"/learning/modules/{view.module.id}",
            )
            for view in found[:PER_GROUP]
        ],
    )


def _mentors(db: Session, text: str) -> Group:
    found = mentoring.directory(db, mentoring.Filters(search=text))
    return Group(
        "mentors",
        "Mentors",
        len(found),
        [
            Hit(str(user.id), user.name, user.job_title or "", f"/mentors/{user.id}")
            for user, _ in found[:PER_GROUP]
        ],
    )
