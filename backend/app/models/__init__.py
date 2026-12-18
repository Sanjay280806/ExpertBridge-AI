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
from app.models.notification import Notification, NotificationPreference
from app.models.review import AIAnswerReview
from app.models.ticket import (
    MentorProfile,
    Tag,
    Ticket,
    TicketAttachment,
    TicketEvent,
    TicketMessage,
    ticket_number_seq,
    ticket_tags,
)

__all__ = [
    "AIAnswerReview",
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
    "MentorProfile",
    "Message",
    "MessageFeedback",
    "MessageSource",
    "Notification",
    "NotificationPreference",
    "Role",
    "Tag",
    "Team",
    "Ticket",
    "TicketAttachment",
    "TicketEvent",
    "TicketMessage",
    "User",
    "UserRole",
    "UserSession",
    "ticket_number_seq",
    "ticket_tags",
    "utcnow",
]
