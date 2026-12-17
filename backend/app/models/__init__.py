"""Importing this package registers every table, which Alembic relies on."""

from app.models.base import Base, utcnow
from app.models.conversation import Conversation, Message, MessageSource
from app.models.evaluation import EvaluationRun
from app.models.feedback import AnswerReport, MessageFeedback
from app.models.identity import AuditLog, Department, Role, Team, User, UserRole, UserSession
from app.models.knowledge import (
    Category,
    KnowledgeAccessGrant,
    KnowledgeChunk,
    KnowledgeSource,
)
from app.models.ticket import Ticket, TicketMessage, ticket_number_seq

__all__ = [
    "AnswerReport",
    "AuditLog",
    "Base",
    "Category",
    "Conversation",
    "Department",
    "EvaluationRun",
    "KnowledgeAccessGrant",
    "KnowledgeChunk",
    "KnowledgeSource",
    "Message",
    "MessageFeedback",
    "MessageSource",
    "Role",
    "Team",
    "Ticket",
    "TicketMessage",
    "User",
    "UserRole",
    "UserSession",
    "ticket_number_seq",
    "utcnow",
]
