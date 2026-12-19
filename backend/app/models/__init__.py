"""Importing this package registers every table, which Alembic relies on."""

from app.models.announcement import Announcement
from app.models.article import (
    KnowledgeArticle,
    KnowledgeArticleReview,
    KnowledgeArticleVersion,
    article_contributors,
    article_related_sources,
    article_tags,
)
from app.models.article_quality import ArticleFeedback, ArticleFlag, ArticleUsageEvent
from app.models.base import Base, utcnow
from app.models.conversation import Conversation, Message, MessageSource
from app.models.evaluation import EvaluationRun
from app.models.feedback import AnswerReport, MessageFeedback
from app.models.identity import (
    AuditLog,
    Department,
    Invitation,
    PasswordReset,
    Role,
    Team,
    User,
    UserRole,
    UserSession,
)
from app.models.knowledge import (
    Category,
    KnowledgeAccessGrant,
    KnowledgeChunk,
    KnowledgeSource,
)
from app.models.learning import (
    ConfidenceCheck,
    LearningAssignment,
    LearningEnrollment,
    LearningLesson,
    LearningModule,
    LearningShare,
    LessonProgress,
    QuizAttempt,
    QuizQuestion,
    Skill,
    SkillAssessment,
    UserInterest,
    UserSkill,
)
from app.models.mentoring import MentorRequest
from app.models.notification import Notification, NotificationPreference
from app.models.review import AIAnswerReview
from app.models.settings import AppSetting
from app.models.ticket import (
    MentorAssignment,
    MentorProfile,
    RoutingRule,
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
    "Announcement",
    "AnswerReport",
    "AppSetting",
    "ArticleFeedback",
    "ArticleFlag",
    "ArticleUsageEvent",
    "AuditLog",
    "Base",
    "Category",
    "ConfidenceCheck",
    "Conversation",
    "Department",
    "EvaluationRun",
    "Invitation",
    "KnowledgeAccessGrant",
    "KnowledgeArticle",
    "KnowledgeArticleReview",
    "KnowledgeArticleVersion",
    "KnowledgeChunk",
    "KnowledgeSource",
    "LearningAssignment",
    "LearningEnrollment",
    "LearningLesson",
    "LearningModule",
    "LearningShare",
    "LessonProgress",
    "MentorAssignment",
    "MentorProfile",
    "MentorRequest",
    "Message",
    "MessageFeedback",
    "MessageSource",
    "Notification",
    "NotificationPreference",
    "PasswordReset",
    "QuizAttempt",
    "QuizQuestion",
    "Role",
    "RoutingRule",
    "Skill",
    "SkillAssessment",
    "Tag",
    "Team",
    "Ticket",
    "TicketAttachment",
    "TicketEvent",
    "TicketMessage",
    "User",
    "UserInterest",
    "UserRole",
    "UserSession",
    "UserSkill",
    "article_contributors",
    "article_related_sources",
    "article_tags",
    "ticket_number_seq",
    "ticket_tags",
    "utcnow",
]
