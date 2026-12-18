"""Who a document or an article is for: the whole organisation, teams, or a restricted group (D8).

This module checks and saves the choice. Who may then read and use it is decided in
app.services.rag.retrieval.
"""

import uuid
from collections.abc import Sequence
from typing import Literal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError
from app.models import KnowledgeAccessGrant, KnowledgeArticle, KnowledgeSource, Role, Team

AccessScope = Literal["organisation", "team", "restricted"]


def options(db: Session) -> tuple[list[Team], list[str]]:
    """The teams and roles that can be chosen."""
    teams = db.scalars(select(Team).options(joinedload(Team.department)).order_by(Team.name))
    return list(teams), list(db.scalars(select(Role.name).order_by(Role.name)))


def new_grants(
    db: Session,
    what: str,
    scope: AccessScope,
    team_ids: Sequence[uuid.UUID],
    roles: Sequence[str],
    actor_id: uuid.UUID,
) -> list[KnowledgeAccessGrant]:
    """Checks a choice. "team" names teams; "restricted" names teams, roles or both.

    `what` is "document" or "article", for the messages.
    """

    def invalid(message: str) -> AppError:
        details = [{"field": "access", "message": message}]
        return AppError(422, "ACCESS_INVALID", message, details)

    team_ids, roles = list(dict.fromkeys(team_ids)), list(dict.fromkeys(roles))
    if scope == "organisation" and (team_ids or roles):
        raise invalid(f"The whole organisation may use this {what}, so choose no teams or roles.")
    if scope == "team" and (not team_ids or roles):
        raise invalid(f"Choose at least one team, and no roles, for a team {what}.")
    if scope == "restricted" and not (team_ids or roles):
        raise invalid(f"Choose at least one team or role that may use this {what}.")

    known_teams = set(db.scalars(select(Team.id).where(Team.id.in_(team_ids))))
    role_ids = dict(db.execute(select(Role.name, Role.id).where(Role.name.in_(roles))).all())
    if len(known_teams) != len(team_ids) or len(role_ids) != len(roles):
        raise invalid("Choose from the listed teams and roles.")
    return [KnowledgeAccessGrant(team_id=id_, created_by=actor_id) for id_ in team_ids] + [
        KnowledgeAccessGrant(role_id=role_ids[name], created_by=actor_id) for name in roles
    ]


def share(
    db: Session,
    item: KnowledgeSource | KnowledgeArticle,
    scope: AccessScope,
    team_ids: Sequence[uuid.UUID],
    roles: Sequence[str],
    actor_id: uuid.UUID,
) -> None:
    """Replaces who may use a saved document or article. The caller commits."""
    what = "article" if isinstance(item, KnowledgeArticle) else "document"
    _replace(db, item, scope, new_grants(db, what, scope, team_ids, roles, actor_id))


def copy(db: Session, source: KnowledgeArticle, target: KnowledgeArticle) -> None:
    """The same readers for another saved article, with those who were chosen one by one."""
    grants = [
        KnowledgeAccessGrant(
            team_id=grant.team_id,
            role_id=grant.role_id,
            user_id=grant.user_id,
            created_by=grant.created_by,
        )
        for grant in source.grants
    ]
    _replace(db, target, source.access_scope, grants)


def _replace(
    db: Session,
    item: KnowledgeSource | KnowledgeArticle,
    scope: str,
    grants: list[KnowledgeAccessGrant],
) -> None:
    parent = (
        KnowledgeAccessGrant.knowledge_article_id
        if isinstance(item, KnowledgeArticle)
        else KnowledgeAccessGrant.knowledge_source_id
    )
    # Deleted first, because the same team can be among the new ones.
    db.execute(delete(KnowledgeAccessGrant).where(parent == item.id))
    db.expire(item, ["grants"])
    item.access_scope = scope
    item.grants = grants


def is_shared_like(
    item: KnowledgeSource | KnowledgeArticle,
    scope: AccessScope,
    team_ids: Sequence[uuid.UUID],
    roles: Sequence[str],
) -> bool:
    """Whether this choice is how the document or article is shared already."""
    teams_now = {grant.team_id for grant in item.grants if grant.team_id}
    roles_now = {grant.role.name for grant in item.grants if grant.role}
    return (item.access_scope, teams_now, roles_now) == (scope, set(team_ids), set(roles))
