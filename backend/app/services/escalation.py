"""Categories, tags, routing rules and escalation settings (slice 6.4, spec §5.3, §5.4, §7.14).

These replace values that were built in since Phases 2 and 3. Without a saved setting the
built-in value applies, so behaviour only changes when an administrator changes something.

Team leads are reviewers (decision of 19 December 2026). When the setting allows it, a team lead
may choose mentors for the juniors of their own team and keep routing rules that send tickets to
mentors of their own team. Nothing else.
"""

import uuid

from sqlalchemy import delete, func, insert, literal, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError, conflict, not_found, permission_denied
from app.core.permissions import Permission, RoleName
from app.models import (
    Category,
    MentorAssignment,
    Role,
    RoutingRule,
    Tag,
    Ticket,
    User,
    UserRole,
    article_tags,
    ticket_tags,
)
from app.services import audit, settings
from app.services.ai import safety
from app.services.auth import CurrentUser
from app.services.org_admin import assign_mentor

PRIORITIES = ("low", "normal", "high")


def _invalid(field: str, message: str) -> AppError:
    return AppError(422, "VALIDATION_ERROR", message, [{"field": field, "message": message}])


def _clean_words(words: list[str]) -> list[str]:
    found: list[str] = []
    for word in words:
        word = " ".join(word.split())
        if word and word.casefold() not in {item.casefold() for item in found}:
            found.append(word)
    return found


# --- What the AI uses -------------------------------------------------------------------------


def ai_rules(db: Session) -> safety.Rules:
    """Read for every question, so a change applies to the next one."""
    categories = db.scalars(select(Category).where(Category.active).order_by(Category.name)).all()
    return safety.Rules(
        categories=tuple(category.name for category in categories),
        keywords=tuple((category.name, tuple(category.keywords or ())) for category in categories),
        attempt_limit=int(settings.get(db, settings.UNRESOLVED_ATTEMPTS)),
    )


# --- Settings ---------------------------------------------------------------------------------


def escalation_settings(db: Session) -> dict:
    return {
        "unresolved_attempts": int(settings.get(db, settings.UNRESOLVED_ATTEMPTS)),
        "default_priority": settings.get(db, settings.DEFAULT_PRIORITY),
        "team_leads_manage": bool(settings.get(db, settings.TEAM_LEADS_MANAGE)),
        "mentor_ticket_limit": int(settings.get(db, settings.MENTOR_TICKET_LIMIT)),
        "respect_working_hours": bool(settings.get(db, settings.RESPECT_WORKING_HOURS)),
        "suggest_after_hours": int(settings.get(db, settings.SUGGEST_AFTER_HOURS)),
    }


def change_settings(db: Session, current: CurrentUser, changes: dict) -> dict:
    keys = {
        "unresolved_attempts": settings.UNRESOLVED_ATTEMPTS,
        "default_priority": settings.DEFAULT_PRIORITY,
        "team_leads_manage": settings.TEAM_LEADS_MANAGE,
        "mentor_ticket_limit": settings.MENTOR_TICKET_LIMIT,
        "respect_working_hours": settings.RESPECT_WORKING_HOURS,
        "suggest_after_hours": settings.SUGGEST_AFTER_HOURS,
    }
    before = escalation_settings(db)
    for name, value in changes.items():
        if before[name] != value:
            settings.put(db, current, keys[name], value)
    return escalation_settings(db)


# --- Categories -------------------------------------------------------------------------------


def categories(db: Session) -> list[tuple[Category, int, int]]:
    """Every category, active or not, with its number of tickets and routing rules."""
    tickets = (
        select(Ticket.category_id, func.count().label("n")).group_by(Ticket.category_id).subquery()
    )
    rules = (
        select(RoutingRule.category_id, func.count().label("n"))
        .group_by(RoutingRule.category_id)
        .subquery()
    )
    rows = db.execute(
        select(Category, func.coalesce(tickets.c.n, 0), func.coalesce(rules.c.n, 0))
        .outerjoin(tickets, tickets.c.category_id == Category.id)
        .outerjoin(rules, rules.c.category_id == Category.id)
        .order_by(Category.name)
    ).all()
    return [(category, n_tickets, n_rules) for category, n_tickets, n_rules in rows]


def _name_free(db: Session, name: str, other_than: uuid.UUID | None = None) -> None:
    query = select(func.count()).where(func.lower(Category.name) == name.lower())
    if other_than is not None:
        query = query.where(Category.id != other_than)
    if db.scalar(query):
        raise conflict("NAME_TAKEN", "Another category already has this name.")


def create_category(
    db: Session, current: CurrentUser, name: str, description: str, keywords: list[str]
) -> Category:
    _name_free(db, name)
    category = Category(name=name, description=description, keywords=_clean_words(keywords))
    db.add(category)
    db.flush()
    audit.record(db, "category.created", "category", category.id, current.id)
    db.commit()
    return category


def update_category(
    db: Session, current: CurrentUser, category_id: uuid.UUID, changes: dict
) -> Category:
    """Deactivating keeps every ticket, article and rule that uses it; it only leaves the lists
    and the AI's choices. Renaming changes the name everywhere at once."""
    category = db.scalar(select(Category).where(Category.id == category_id).with_for_update())
    if category is None:
        raise not_found("category")
    if "name" in changes:
        _name_free(db, changes["name"], category.id)
    if "keywords" in changes:
        changes = {**changes, "keywords": _clean_words(changes["keywords"])}
    changed = sorted(key for key, value in changes.items() if getattr(category, key) != value)
    for key in changed:
        setattr(category, key, changes[key])
    if changed:
        audit.record(db, "category.updated", "category", category.id, current.id, fields=changed)
    db.commit()
    return category


# --- Tags -------------------------------------------------------------------------------------


def tags(db: Session) -> list[tuple[Tag, int, int]]:
    """Every tag with how many tickets and articles use it."""
    on_tickets = (
        select(ticket_tags.c.tag_id, func.count().label("n"))
        .group_by(ticket_tags.c.tag_id)
        .subquery()
    )
    on_articles = (
        select(article_tags.c.tag_id, func.count().label("n"))
        .group_by(article_tags.c.tag_id)
        .subquery()
    )
    rows = db.execute(
        select(Tag, func.coalesce(on_tickets.c.n, 0), func.coalesce(on_articles.c.n, 0))
        .outerjoin(on_tickets, on_tickets.c.tag_id == Tag.id)
        .outerjoin(on_articles, on_articles.c.tag_id == Tag.id)
        .order_by(Tag.name)
    ).all()
    return [(tag, n_tickets, n_articles) for tag, n_tickets, n_articles in rows]


def _tag(db: Session, tag_id: uuid.UUID) -> Tag:
    tag = db.scalar(select(Tag).where(Tag.id == tag_id).with_for_update())
    if tag is None:
        raise not_found("tag")
    return tag


def rename_tag(db: Session, current: CurrentUser, tag_id: uuid.UUID, name: str) -> Tag:
    tag = _tag(db, tag_id)
    name = name.lstrip("#").strip().lower()
    if name == tag.name:
        return tag
    if db.scalar(select(func.count()).where(Tag.name == name)):
        raise conflict("TAG_EXISTS", "This tag exists already. Merge the two instead.")
    old = tag.name
    tag.name = name
    db.execute(update(RoutingRule).where(RoutingRule.tag == old).values(tag=name))
    audit.record(db, "tag.renamed", "tag", tag.id, current.id, old=old, new=name)
    db.commit()
    return tag


def merge_tag(db: Session, current: CurrentUser, tag_id: uuid.UUID, into_id: uuid.UUID) -> Tag:
    """Every ticket and article with the tag gets the other one instead; the tag is removed."""
    if tag_id == into_id:
        raise _invalid("into_id", "Choose another tag to merge into.")
    tag, into = _tag(db, tag_id), _tag(db, into_id)
    for table, owner in ((ticket_tags, "ticket_id"), (article_tags, "article_id")):
        column = table.c[owner]
        already = select(column).where(table.c.tag_id == into.id)
        db.execute(
            insert(table).from_select(
                [owner, "tag_id"],
                select(column, literal(into.id, type_=table.c.tag_id.type)).where(
                    table.c.tag_id == tag.id, column.not_in(already)
                ),
            )
        )
        db.execute(delete(table).where(table.c.tag_id == tag.id))
    db.execute(update(RoutingRule).where(RoutingRule.tag == tag.name).values(tag=into.name))
    audit.record(db, "tag.merged", "tag", into.id, current.id, merged=tag.name, into=into.name)
    db.delete(tag)
    db.commit()
    return into


# --- Team leads -------------------------------------------------------------------------------


def team_lead_scope(db: Session, current: CurrentUser) -> uuid.UUID | None:
    """The team a team lead may manage, or None when they may not (or are no team lead)."""
    if not current.can(Permission.LEAD_TEAM):
        return None
    return current.user.team_id


def _scope(db: Session, current: CurrentUser) -> uuid.UUID | None:
    """None for administrators (everything). A team for an allowed team lead. Else refused."""
    if current.can(Permission.MANAGE_ESCALATION):
        return None
    team_id = team_lead_scope(db, current)
    if team_id is None:
        raise permission_denied()
    return team_id


def team_members(db: Session, current: CurrentUser) -> list[tuple[User, User | None]]:
    """The juniors of the team lead's team, with their mentor."""
    team_id = team_lead_scope(db, current)
    if team_id is None:
        raise permission_denied()
    juniors = db.scalars(
        select(User)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(User.team_id == team_id, User.is_active, Role.name == RoleName.JUNIOR)
        .order_by(User.name)
    ).all()
    mentors = dict(
        db.execute(
            select(MentorAssignment.junior_user_id, User)
            .join(User, User.id == MentorAssignment.mentor_user_id)
            .where(
                MentorAssignment.active,
                MentorAssignment.junior_user_id.in_([junior.id for junior in juniors]),
            )
        ).all()
    )
    return [(junior, mentors.get(junior.id)) for junior in juniors]


def team_lead_assign(
    db: Session, current: CurrentUser, junior_id: uuid.UUID, mentor_id: uuid.UUID | None
) -> User | None:
    """Only for a junior of the team lead's own team, and only while the setting allows it."""
    team_id = team_lead_scope(db, current)
    junior = db.get(User, junior_id)
    if team_id is None or junior is None or junior.team_id != team_id:
        raise permission_denied()
    return assign_mentor(db, current, junior_id, mentor_id)


# --- Routing rules ----------------------------------------------------------------------------


def rules(db: Session, current: CurrentUser) -> list[RoutingRule]:
    """Every rule in order. A team lead sees the rules for mentors of their team."""
    team_id = _scope(db, current)
    query = (
        select(RoutingRule)
        .options(selectinload(RoutingRule.category), selectinload(RoutingRule.mentor))
        .order_by(RoutingRule.position, RoutingRule.created_at)
    )
    if team_id is not None:
        query = query.join(User, User.id == RoutingRule.mentor_user_id).where(
            User.team_id == team_id
        )
    return list(db.scalars(query))


def _mentor_for_rule(db: Session, mentor_id: uuid.UUID, team_id: uuid.UUID | None) -> User:
    mentor = db.get(User, mentor_id)
    is_mentor = mentor is not None and db.scalar(
        select(func.count())
        .select_from(UserRole)
        .join(Role, Role.id == UserRole.role_id)
        .where(UserRole.user_id == mentor.id, Role.name == RoleName.MENTOR)
    )
    if not is_mentor or not mentor.is_active:
        raise _invalid("mentor_user_id", "Choose an active person with the mentor role.")
    if team_id is not None and mentor.team_id != team_id:
        raise _invalid("mentor_user_id", "Choose a mentor of your own team.")
    return mentor


def create_rule(
    db: Session,
    current: CurrentUser,
    *,
    category_id: uuid.UUID | None,
    tag: str | None,
    mentor_id: uuid.UUID,
) -> RoutingRule:
    team_id = _scope(db, current)
    # Cleaned as ticket tags are, so "#Pay" matches a ticket tagged "pay".
    tag = tag.lstrip("#").strip().lower() if tag else None
    if category_id is None and not tag:
        raise _invalid("category_id", "Choose a category, a tag, or both.")
    if category_id is not None:
        category = db.get(Category, category_id)
        if category is None or not category.active:
            raise _invalid("category_id", "Choose one of the active categories.")
    _mentor_for_rule(db, mentor_id, team_id)
    last = db.scalar(select(func.max(RoutingRule.position))) or 0
    rule = RoutingRule(
        position=last + 1,
        category_id=category_id,
        tag=tag,
        mentor_user_id=mentor_id,
        created_by_user_id=current.id,
    )
    db.add(rule)
    db.flush()
    audit.record(db, "routing_rule.created", "routing_rule", rule.id, current.id)
    db.commit()
    return rule


def _rule(db: Session, current: CurrentUser, rule_id: uuid.UUID) -> RoutingRule:
    team_id = _scope(db, current)
    rule = db.scalar(select(RoutingRule).where(RoutingRule.id == rule_id).with_for_update())
    if rule is None or (team_id is not None and rule.mentor.team_id != team_id):
        raise not_found("routing rule")
    return rule


def update_rule(
    db: Session, current: CurrentUser, rule_id: uuid.UUID, changes: dict
) -> RoutingRule:
    rule = _rule(db, current, rule_id)
    changed = sorted(key for key, value in changes.items() if getattr(rule, key) != value)
    for key in changed:
        setattr(rule, key, changes[key])
    if changed:
        audit.record(
            db, "routing_rule.updated", "routing_rule", rule.id, current.id, fields=changed
        )
    db.commit()
    return rule


def delete_rule(db: Session, current: CurrentUser, rule_id: uuid.UUID) -> None:
    rule = _rule(db, current, rule_id)
    audit.record(db, "routing_rule.deleted", "routing_rule", rule.id, current.id)
    db.delete(rule)
    db.commit()
