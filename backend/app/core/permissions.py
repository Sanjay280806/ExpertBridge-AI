"""Which role may do what. Rules about single records live next to each service.

The interface hides controls for convenience. These checks are what protects the data.
"""

from enum import StrEnum


class RoleName(StrEnum):
    JUNIOR = "junior"
    MENTOR = "mentor"
    REVIEWER = "reviewer"
    ADMIN = "admin"


ROLE_DESCRIPTIONS = {
    RoleName.JUNIOR: "Junior employee: asks the AI assistant and requests help from mentors",
    RoleName.MENTOR: "Senior employee: answers and resolves escalated questions",
    RoleName.REVIEWER: "Knowledge reviewer or team lead: looks after the quality of knowledge",
    RoleName.ADMIN: "Administrator: manages users, documents and settings",
}


class Permission(StrEnum):
    USE_ASSISTANT = "assistant.use"
    CREATE_TICKET = "tickets.create"
    WORK_TICKETS = "tickets.work"
    MANAGE_KNOWLEDGE = "knowledge.manage"
    VIEW_SYSTEM = "system.view"
    # Reported AI answers: only the reported question and answer, never the conversation (D15).
    REVIEW_ANSWERS = "answers.review"


_EVERYONE = {Permission.USE_ASSISTANT, Permission.CREATE_TICKET}

ROLE_PERMISSIONS: dict[str, set[Permission]] = {
    RoleName.JUNIOR: _EVERYONE,
    RoleName.MENTOR: _EVERYONE | {Permission.WORK_TICKETS},
    RoleName.REVIEWER: _EVERYONE | {Permission.MANAGE_KNOWLEDGE, Permission.REVIEW_ANSWERS},
    # Administrators cannot open tickets or conversations that are not their own (decision D17).
    RoleName.ADMIN: _EVERYONE | {Permission.MANAGE_KNOWLEDGE, Permission.VIEW_SYSTEM},
}


def permissions_for(roles: list[str]) -> set[Permission]:
    return set().union(*(ROLE_PERMISSIONS.get(role, set()) for role in roles))
