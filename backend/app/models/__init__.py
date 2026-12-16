"""Importing this package registers every table, which Alembic relies on."""

from app.models.base import Base, utcnow
from app.models.conversation import Conversation, Message, MessageSource
from app.models.identity import AuditLog, Role, User, UserRole, UserSession
from app.models.knowledge import KnowledgeChunk, KnowledgeSource
from app.models.ticket import Ticket, TicketMessage, ticket_number_seq

__all__ = [
    "AuditLog",
    "Base",
    "Conversation",
    "KnowledgeChunk",
    "KnowledgeSource",
    "Message",
    "MessageSource",
    "Role",
    "Ticket",
    "TicketMessage",
    "User",
    "UserRole",
    "UserSession",
    "ticket_number_seq",
    "utcnow",
]
