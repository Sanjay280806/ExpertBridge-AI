"""Skills, learning modules, lessons, quizzes and each person's progress (spec §7.11, §11.5)."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created, one_of, short_text, updated, uuid_pk
from app.models.identity import User
from app.models.knowledge import Category

# Skill levels, from 1 to 5. The labels are in services/learning/levels.py.
MIN_LEVEL, MAX_LEVEL = 1, 5
DIFFICULTIES = ("beginner", "intermediate", "advanced")
MODULE_STATUSES = ("draft", "published", "archived")
ENROLLMENT_STATUSES = ("enrolled", "completed")
# A recommendation is a suggestion with a reason; an assignment is a module to do (slice 5.6).
ASSIGNMENT_KINDS = ("recommended", "assigned")
# Optional before and after confidence checks (slice 5.7, D19).
CONFIDENCE_SUBJECTS = ("module", "ticket")
CONFIDENCE_STAGES = ("before", "after")


def _level(column: str, nullable: bool = False) -> CheckConstraint:
    rule = f"{column} BETWEEN {MIN_LEVEL} AND {MAX_LEVEL}"
    return CheckConstraint(f"{column} IS NULL OR {rule}" if nullable else rule, name=f"{column}")


class Skill(Base):
    """A skill in the catalogue. `target_level` is what a junior should reach; it can be changed."""

    __tablename__ = "skills"
    __table_args__ = (_level("target_level"),)

    id: Mapped[uuid_pk]
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL")
    )
    target_level: Mapped[int] = mapped_column(default=3, server_default="3")
    sort_order: Mapped[int] = mapped_column(default=0, server_default="0")
    created_at: Mapped[created]

    category: Mapped[Category | None] = relationship()


class UserSkill(Base):
    """One person's levels for one skill. Only they and the services acting for them read it.

    `self_assessed_level` is what the person says. `assessed_level` comes only from passed quizzes,
    never from conversations (§7.11). `target_level` overrides the skill's target when set.
    """

    __tablename__ = "user_skills"
    __table_args__ = (
        UniqueConstraint("user_id", "skill_id"),
        _level("self_assessed_level", nullable=True),
        _level("assessed_level", nullable=True),
        _level("target_level", nullable=True),
    )

    id: Mapped[uuid_pk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    self_assessed_level: Mapped[int | None]
    assessed_level: Mapped[int | None]
    target_level: Mapped[int | None]
    # Chosen by the person as a skill to develop, at onboarding or later (§7.2).
    is_learning_goal: Mapped[bool] = mapped_column(default=False, server_default=false())
    updated_at: Mapped[updated]

    skill: Mapped[Skill] = relationship()


class UserInterest(Base):
    """An area a person is interested in: one of the categories (§7.2). Feeds recommendations."""

    __tablename__ = "user_interests"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[created]


class LearningModule(Base):
    __tablename__ = "learning_modules"
    __table_args__ = (
        one_of("difficulty", DIFFICULTIES),
        one_of("status", MODULE_STATUSES),
        CheckConstraint("estimated_minutes > 0", name="estimated_minutes"),
        Index(None, "skill_id", "status"),
    )

    id: Mapped[uuid_pk]
    title: Mapped[short_text] = mapped_column(unique=True)
    description: Mapped[str] = mapped_column(Text)
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skills.id", ondelete="RESTRICT"))
    difficulty: Mapped[str] = mapped_column(String(20))
    estimated_minutes: Mapped[int]
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[created]
    updated_at: Mapped[updated]

    skill: Mapped[Skill] = relationship()
    lessons: Mapped[list["LearningLesson"]] = relationship(
        order_by="LearningLesson.sort_order", back_populates="module"
    )
    questions: Mapped[list["QuizQuestion"]] = relationship(order_by="QuizQuestion.sort_order")


class ModulePrerequisite(Base):
    """A module to complete before another one (slice 7.5). Advice, never a lock."""

    __tablename__ = "module_prerequisites"
    __table_args__ = (CheckConstraint("module_id <> prerequisite_id", name="not_itself"),)

    module_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_modules.id", ondelete="CASCADE"), primary_key=True
    )
    prerequisite_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_modules.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class LearningPath(Base):
    """Modules in a recommended order (slice 7.5). Progress follows from the modules completed, so
    nothing about a person is stored here."""

    __tablename__ = "learning_paths"
    __table_args__ = (one_of("status", MODULE_STATUSES),)

    id: Mapped[uuid_pk]
    title: Mapped[short_text] = mapped_column(unique=True)
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[created]
    updated_at: Mapped[updated]

    steps: Mapped[list["LearningPathStep"]] = relationship(
        order_by="LearningPathStep.position", cascade="all, delete-orphan"
    )


class LearningPathStep(Base):
    __tablename__ = "learning_path_steps"

    path_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_paths.id", ondelete="CASCADE"), primary_key=True
    )
    module_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_modules.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    position: Mapped[int]

    module: Mapped[LearningModule] = relationship()


class LearningLesson(Base):
    __tablename__ = "learning_lessons"
    __table_args__ = (UniqueConstraint("module_id", "sort_order"),)

    id: Mapped[uuid_pk]
    module_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_modules.id", ondelete="CASCADE")
    )
    title: Mapped[short_text]
    content_markdown: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int]

    module: Mapped[LearningModule] = relationship(back_populates="lessons")


class LearningEnrollment(Base):
    __tablename__ = "learning_enrollments"
    __table_args__ = (
        UniqueConstraint("module_id", "user_id"),
        one_of("status", ENROLLMENT_STATUSES),
        Index(None, "user_id", "status"),
    )

    id: Mapped[uuid_pk]
    module_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_modules.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Empty when the person enrolled themselves. Mentor and admin assignments come in slice 5.6.
    assigned_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(20), default="enrolled", server_default="enrolled")
    enrolled_at: Mapped[created]
    completed_at: Mapped[datetime | None]

    module: Mapped[LearningModule] = relationship()
    user: Mapped[User] = relationship(foreign_keys=[user_id])


class LessonProgress(Base):
    __tablename__ = "lesson_progress"
    __table_args__ = (UniqueConstraint("enrollment_id", "lesson_id"),)

    id: Mapped[uuid_pk]
    enrollment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_enrollments.id", ondelete="CASCADE")
    )
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_lessons.id", ondelete="CASCADE")
    )
    completed_at: Mapped[created]


class QuizQuestion(Base):
    """`correct_option` and `explanation` are sent only after an attempt is submitted."""

    __tablename__ = "quiz_questions"
    __table_args__ = (
        UniqueConstraint("module_id", "sort_order"),
        CheckConstraint("correct_option >= 0", name="correct_option"),
    )

    id: Mapped[uuid_pk]
    module_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_modules.id", ondelete="CASCADE")
    )
    question: Mapped[str] = mapped_column(Text)
    options_json: Mapped[list[str]] = mapped_column(JSONB)
    correct_option: Mapped[int]
    explanation: Mapped[str] = mapped_column(Text)
    sort_order: Mapped[int]


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"
    __table_args__ = (Index(None, "user_id", "module_id", "attempted_at"),)

    id: Mapped[uuid_pk]
    module_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_modules.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    score: Mapped[int]
    total_questions: Mapped[int]
    # The chosen option for each question ID, as sent.
    answers_json: Mapped[dict[str, int]] = mapped_column(JSONB)
    # Each question as it was answered: text, options, the choice, the correct option and the
    # explanation (slice 5.5). Later edits to the quiz do not change a past attempt. `None` for
    # attempts made before this was kept.
    review_json: Mapped[list[dict] | None] = mapped_column(JSONB, default=None)
    attempted_at: Mapped[created]

    module: Mapped[LearningModule] = relationship()


class SkillAssessment(Base):
    """Each self-assessment as it was given, so a person can see how their rating changed
    (slice 5.6). Only the person sees it."""

    __tablename__ = "skill_assessments"
    __table_args__ = (_level("level"), Index(None, "user_id", "created_at"))

    id: Mapped[uuid_pk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    level: Mapped[int]
    created_at: Mapped[created]

    skill: Mapped[Skill] = relationship()


class LearningAssignment(Base):
    """A module that a mentor recommends to, or a mentor or administrator assigns to, a learner
    (slice 5.6). Withdrawn ones are kept. At most one is open per learner and module."""

    __tablename__ = "learning_assignments"
    __table_args__ = (
        one_of("kind", ASSIGNMENT_KINDS),
        Index(
            "uq_learning_assignments_open",
            "user_id",
            "module_id",
            unique=True,
            postgresql_where=text("withdrawn_at IS NULL"),
        ),
    )

    id: Mapped[uuid_pk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    module_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_modules.id", ondelete="CASCADE")
    )
    assigned_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
    due_date: Mapped[date | None]
    created_at: Mapped[created]
    withdrawn_at: Mapped[datetime | None]

    module: Mapped[LearningModule] = relationship()
    learner: Mapped[User] = relationship(foreign_keys=[user_id])
    assigned_by: Mapped[User | None] = relationship(foreign_keys=[assigned_by_user_id])


class LearningShare(Base):
    """A learner's consent to show their learning progress to their mentor (slice 5.7).

    Withdrawing sets `withdrawn_at`; the row is kept as a record of the consent. The mentor sees the
    progress only while a row is open and they are still the learner's active mentor, checked on
    every request.
    """

    __tablename__ = "learning_shares"
    __table_args__ = (
        Index(
            "uq_learning_shares_open",
            "user_id",
            "mentor_user_id",
            unique=True,
            postgresql_where=text("withdrawn_at IS NULL"),
        ),
    )

    id: Mapped[uuid_pk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    mentor_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[created]
    withdrawn_at: Mapped[datetime | None]


class ConfidenceCheck(Base):
    """How confident a person felt, from 1 to 5, before and after a module or a resolved ticket
    (slice 5.7, D19). Optional, off until the organisation switches it on. Only the person sees
    their own answers."""

    __tablename__ = "confidence_checks"
    __table_args__ = (
        one_of("subject_type", CONFIDENCE_SUBJECTS),
        one_of("stage", CONFIDENCE_STAGES),
        _level("rating"),
        UniqueConstraint("user_id", "subject_type", "subject_id", "stage"),
    )

    id: Mapped[uuid_pk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    subject_type: Mapped[str] = mapped_column(String(20))
    # A module or a ticket. No foreign key, because it points at either.
    subject_id: Mapped[uuid.UUID]
    stage: Mapped[str] = mapped_column(String(10))
    rating: Mapped[int]
    created_at: Mapped[created]
