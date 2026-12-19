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
    # Write articles: from a ticket they resolved (slice 4.1), or without one (slice 4.2).
    PROPOSE_ARTICLES = "articles.propose"
    # Approve or reject articles, never one they wrote, own or changed (decision D16).
    REVIEW_ARTICLES = "articles.review"
    # Skills, modules, lessons and quizzes (slice 5.4). Never anyone's progress or results.
    MANAGE_LEARNING = "learning.manage"
    # Recommend or assign modules (slice 5.6): mentors only to juniors they mentor, admins to
    # anyone. Never shows the learner's progress.
    ASSIGN_LEARNING = "learning.assign"
    # Find a mentor and ask them to become yours (slice 5.8).
    REQUEST_MENTOR = "mentors.request"
    # Keep your own mentor profile, and accept or decline requests to mentor (slice 5.8).
    PROVIDE_MENTORING = "mentoring.provide"
    # List, invite, edit, deactivate and reactivate people, and choose whether anyone may
    # register (slice 6.1). Never their conversations or tickets (decision D17).
    MANAGE_USERS = "users.manage"


_EVERYONE = {Permission.USE_ASSISTANT, Permission.CREATE_TICKET}

ROLE_PERMISSIONS: dict[str, set[Permission]] = {
    RoleName.JUNIOR: _EVERYONE | {Permission.REQUEST_MENTOR},
    RoleName.MENTOR: _EVERYONE
    | {
        Permission.WORK_TICKETS,
        Permission.PROPOSE_ARTICLES,
        Permission.ASSIGN_LEARNING,
        Permission.PROVIDE_MENTORING,
    },
    # Only reviewers approve articles for general reuse, not administrators (spec section 7.8).
    RoleName.REVIEWER: _EVERYONE
    | {
        Permission.MANAGE_KNOWLEDGE,
        Permission.REVIEW_ANSWERS,
        Permission.PROPOSE_ARTICLES,
        Permission.REVIEW_ARTICLES,
    },
    # Administrators cannot open tickets or conversations that are not their own (decision D17).
    RoleName.ADMIN: _EVERYONE
    | {
        Permission.MANAGE_KNOWLEDGE,
        Permission.VIEW_SYSTEM,
        Permission.PROPOSE_ARTICLES,
        Permission.MANAGE_LEARNING,
        Permission.ASSIGN_LEARNING,
        Permission.MANAGE_USERS,
    },
}


def permissions_for(roles: list[str]) -> set[Permission]:
    return set().union(*(ROLE_PERMISSIONS.get(role, set()) for role in roles))
