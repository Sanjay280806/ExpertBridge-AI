"""Categories, tags, routing rules and escalation settings (slice 6.4).

Administrators manage everything here. A reviewer who leads a team may, while the organisation
allows it, choose mentors for the juniors of their team and keep routing rules for its mentors.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select

from app.api.deps import Db, SignedIn, require
from app.core.errors import permission_denied
from app.core.permissions import Permission
from app.models import Category, Team, User
from app.schemas import (
    ApplySuggestionIn,
    CategoryAdminOut,
    CategoryIn,
    CategoryOut,
    CategoryPatch,
    EscalationSettingsIn,
    EscalationSettingsOut,
    MentorIn,
    Person,
    RoutingRuleIn,
    RoutingRuleOut,
    RoutingRulePatch,
    TagAdminOut,
    TagMergeIn,
    TagRenameIn,
    TeamLeadOut,
    TeamMemberOut,
    TeamMentorChoice,
    TeamOut,
    TicketSuggestionOut,
)
from app.services import escalation
from app.services.auth import CurrentUser
from app.services.people import who_may
from app.services.tickets import service as tickets
from app.services.tickets import suggestions

router = APIRouter(tags=["escalation"])
Manager = Annotated[CurrentUser, Depends(require(Permission.MANAGE_ESCALATION))]


# --- Categories -------------------------------------------------------------------------------


def _category(category: Category, tickets: int = 0, rules: int = 0) -> CategoryAdminOut:
    return CategoryAdminOut(
        id=category.id,
        name=category.name,
        description=category.description or "",
        keywords=list(category.keywords or []),
        active=category.active,
        tickets=tickets,
        rules=rules,
    )


@router.get("/admin/categories")
def list_categories(db: Db, _: Manager) -> list[CategoryAdminOut]:
    """Every category, inactive ones included, with how many tickets and rules use it."""
    return [_category(*row) for row in escalation.categories(db)]


@router.post("/admin/categories", status_code=status.HTTP_201_CREATED)
def create_category(body: CategoryIn, db: Db, current: Manager) -> CategoryAdminOut:
    """Names are unique, ignoring case (`409 NAME_TAKEN`). Keywords help the AI suggest it."""
    category = escalation.create_category(db, current, body.name, body.description, body.keywords)
    return _category(category)


@router.patch("/admin/categories/{category_id}")
def update_category(
    category_id: uuid.UUID, body: CategoryPatch, db: Db, current: Manager
) -> CategoryAdminOut:
    """`active: false` hides it from new tickets and the AI; existing records keep it."""
    escalation.update_category(db, current, category_id, body.model_dump(exclude_unset=True))
    return next(_category(*row) for row in escalation.categories(db) if row[0].id == category_id)


# --- Tags -------------------------------------------------------------------------------------


@router.get("/admin/tags")
def list_tags(db: Db, _: Manager) -> list[TagAdminOut]:
    return [
        TagAdminOut(id=tag.id, name=tag.name, tickets=tickets, articles=articles)
        for tag, tickets, articles in escalation.tags(db)
    ]


def _tag_out(db: Db, tag_id: uuid.UUID) -> TagAdminOut:
    tag, tickets, articles = next(row for row in escalation.tags(db) if row[0].id == tag_id)
    return TagAdminOut(id=tag.id, name=tag.name, tickets=tickets, articles=articles)


@router.patch("/admin/tags/{tag_id}")
def rename_tag(tag_id: uuid.UUID, body: TagRenameIn, db: Db, current: Manager) -> TagAdminOut:
    """Renames it on every ticket, article and rule. An existing name is `409 TAG_EXISTS`."""
    escalation.rename_tag(db, current, tag_id, body.name)
    return _tag_out(db, tag_id)


@router.post("/admin/tags/{tag_id}/merge")
def merge_tag(tag_id: uuid.UUID, body: TagMergeIn, db: Db, current: Manager) -> TagAdminOut:
    """Moves everything with this tag to the other one and removes this tag."""
    into = escalation.merge_tag(db, current, tag_id, body.into_id)
    return _tag_out(db, into.id)


# --- Settings ---------------------------------------------------------------------------------


@router.get("/admin/escalation-settings")
def get_settings(db: Db, _: Manager) -> EscalationSettingsOut:
    return EscalationSettingsOut(**escalation.escalation_settings(db))


@router.put("/admin/escalation-settings")
def put_settings(body: EscalationSettingsIn, db: Db, current: Manager) -> EscalationSettingsOut:
    """Only the fields sent change. They apply to the next question and the next ticket."""
    changed = escalation.change_settings(db, current, body.model_dump(exclude_unset=True))
    return EscalationSettingsOut(**changed)


# --- Routing rules ----------------------------------------------------------------------------


@router.get("/routing-rules")
def list_rules(db: Db, current: SignedIn) -> list[RoutingRuleOut]:
    """In the order they are tried. A team lead sees those for mentors of their own team."""
    return [RoutingRuleOut.of(rule) for rule in escalation.rules(db, current)]


@router.post("/routing-rules", status_code=status.HTTP_201_CREATED)
def create_rule(body: RoutingRuleIn, db: Db, current: SignedIn) -> RoutingRuleOut:
    """Tried after the junior's own choice of mentor and before the built-in rules. The first
    matching rule whose mentor is available wins."""
    rule = escalation.create_rule(
        db, current, category_id=body.category_id, tag=body.tag, mentor_id=body.mentor_user_id
    )
    db.refresh(rule)
    return RoutingRuleOut.of(rule)


@router.patch("/routing-rules/{rule_id}")
def update_rule(
    rule_id: uuid.UUID, body: RoutingRulePatch, db: Db, current: SignedIn
) -> RoutingRuleOut:
    rule = escalation.update_rule(db, current, rule_id, body.model_dump(exclude_unset=True))
    db.refresh(rule)
    return RoutingRuleOut.of(rule)


@router.delete("/routing-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(rule_id: uuid.UUID, db: Db, current: SignedIn) -> Response:
    escalation.delete_rule(db, current, rule_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Suggestions (slice 7.4) --------------------------------------------------------------------


def _suggestions(db: Db, current: CurrentUser) -> list[TicketSuggestionOut]:
    return [
        TicketSuggestionOut(
            ticket_id=item.ticket.id,
            ticket_number=item.ticket.ticket_number,
            category=item.ticket.category.name if item.ticket.category else None,
            priority=item.ticket.priority,
            status=item.ticket.status,
            waiting_hours=item.waiting_hours,
            current_mentor=Person.model_validate(item.ticket.assigned_to)
            if item.ticket.assigned_to
            else None,
            suggested_mentor=Person.model_validate(item.mentor),
            reason=item.reason,
            can_open=tickets.may_assign(current, item.ticket),
        )
        for item in suggestions.listing(db, current)
    ]


@router.get("/ticket-suggestions")
def list_suggestions(db: Db, current: SignedIn) -> list[TicketSuggestionOut]:
    """Tickets that may be better off with another mentor, with the reason. Administrators get all
    of them, without the title; mentors those they could assign. Nothing moves by itself."""
    return _suggestions(db, current)


@router.post("/ticket-suggestions/{ticket_id}/apply")
def apply_suggestion(
    ticket_id: uuid.UUID, body: ApplySuggestionIn, db: Db, current: SignedIn
) -> list[TicketSuggestionOut]:
    """Gives the ticket to the suggested mentor, who accepts or declines it as usual. Returns what
    is left. `409 SUGGESTION_CHANGED` when it is out of date."""
    suggestions.apply(db, current, ticket_id, body.mentor_id)
    return _suggestions(db, current)


# --- Team leads -------------------------------------------------------------------------------


def _team_view(db: Db, current: CurrentUser) -> TeamLeadOut:
    team_id = escalation.team_lead_scope(db, current)
    if team_id is None:
        raise permission_denied()
    members = escalation.team_members(db, current)
    mentors = db.scalars(who_may(Permission.PROVIDE_MENTORING).order_by(User.name)).all()
    categories = db.scalars(select(Category).where(Category.active).order_by(Category.name))
    return TeamLeadOut(
        team=TeamOut.of(db.get(Team, team_id)),
        members=[
            TeamMemberOut(
                id=junior.id,
                name=junior.name,
                job_title=junior.job_title,
                mentor=Person.model_validate(mentor) if mentor else None,
            )
            for junior, mentor in members
        ],
        mentors=[
            TeamMentorChoice(
                id=mentor.id,
                name=mentor.name,
                job_title=mentor.job_title,
                in_team=mentor.team_id == team_id,
            )
            for mentor in mentors
        ],
        categories=[CategoryOut.model_validate(category) for category in categories],
    )


@router.get("/team")
def my_team(db: Db, current: SignedIn) -> TeamLeadOut:
    """For a team lead while the organisation allows team leads to manage; else `403`."""
    return _team_view(db, current)


@router.put("/team/members/{user_id}/mentor")
def set_member_mentor(user_id: uuid.UUID, body: MentorIn, db: Db, current: SignedIn) -> TeamLeadOut:
    """A junior of the team lead's own team only. Both people are notified."""
    escalation.team_lead_assign(db, current, user_id, body.mentor_user_id)
    db.expire_all()
    return _team_view(db, current)
