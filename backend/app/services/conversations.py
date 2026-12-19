"""Private conversations between one employee and the AI assistant."""

import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import get_settings
from app.core.errors import AppError, conflict, not_found
from app.core.rate_limit import check_rate_limit
from app.models import Conversation, Message, MessageSource, Ticket, utcnow
from app.schemas import ConversationOut
from app.services import article_quality, escalation, feedback, registry
from app.services.ai import history, safety
from app.services.ai.answering import PROMPT_VERSION, Answer, Restart, stream_answer
from app.services.ai.outage import outage
from app.services.ai.provider import AINotConfigured, AIUnavailable
from app.services.auth import CurrentUser
from app.services.rag.embeddings import EmbeddingError
from app.services.rag.retrieval import RetrievedChunk, Viewer, retrieve_follow_up, viewer_of
from app.services.rag.vector_store import VectorStoreError

logger = logging.getLogger("app.conversations")

_WHAT_NEXT = "Your question has been saved. You can try again, or choose **Ask a senior employee**."


def get_owned(db: Session, current: CurrentUser, conversation_id: uuid.UUID) -> Conversation:
    """Every read and write goes through here. Other people's conversations are 'not found'."""
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.owner_user_id == current.id
        )
    )
    if conversation is None:
        raise not_found("conversation")
    return conversation


def list_owned(
    db: Session,
    current: CurrentUser,
    limit: int,
    offset: int,
    *,
    status: str = "active",
    search: str | None = None,
) -> tuple[list[Conversation], int]:
    """The owner's conversations, newest activity first. Search looks in titles and messages."""
    mine = [Conversation.owner_user_id == current.id, Conversation.status == status]
    if search:
        in_messages = (
            select(Message.id)
            .where(
                Message.conversation_id == Conversation.id,
                Message.sender_type.in_(("user", "assistant")),
                Message.content.icontains(search, autoescape=True),
            )
            .exists()
        )
        mine.append(or_(Conversation.title.icontains(search, autoescape=True), in_messages))
    total = db.scalar(select(func.count()).select_from(Conversation).where(*mine)) or 0
    items = db.scalars(
        select(Conversation)
        .where(*mine)
        .order_by(Conversation.updated_at.desc(), Conversation.id)
        .limit(limit)
        .offset(offset)
    )
    return list(items), total


def escalated_ids(db: Session, conversations: list[Conversation]) -> set[uuid.UUID]:
    """Conversations from which the owner sent a question to a mentor."""
    ids = [c.id for c in conversations]
    if not ids:
        return set()
    return set(
        db.scalars(select(Ticket.conversation_id).where(Ticket.conversation_id.in_(ids)).distinct())
    )


def summaries(db: Session, conversations: list[Conversation]) -> list[ConversationOut]:
    """As lists show them, with the mark for a question that was sent to a mentor."""
    escalated = escalated_ids(db, conversations)
    return [
        ConversationOut.model_validate(item).model_copy(update={"escalated": item.id in escalated})
        for item in conversations
    ]


def linked_tickets(db: Session, current: CurrentUser, conversation: Conversation) -> list[Ticket]:
    """The owner's own tickets made from this conversation, oldest first (slice 3.6)."""
    return list(
        db.scalars(
            select(Ticket)
            .where(
                Ticket.conversation_id == conversation.id,
                Ticket.created_by_user_id == current.id,
            )
            .options(joinedload(Ticket.assigned_to))
            .order_by(Ticket.created_at, Ticket.id)
        )
    )


def update(
    db: Session,
    conversation: Conversation,
    *,
    title: str | None = None,
    status: str | None = None,
) -> Conversation:
    if title is not None:
        conversation.title = " ".join(title.split())
    if status is not None:
        conversation.status = status
    db.commit()
    return conversation


def create(db: Session, current: CurrentUser) -> Conversation:
    conversation = Conversation(owner_user_id=current.id, title="New conversation")
    db.add(conversation)
    db.commit()
    return conversation


def list_messages(
    db: Session, conversation: Conversation, limit: int, offset: int
) -> tuple[list[Message], int]:
    """Newest page first in paging, oldest first inside the page.

    Also holds the notices and the resolution from the owner's tickets (slice 3.6, D13).
    """
    mine = Message.conversation_id == conversation.id
    total = db.scalar(select(func.count()).select_from(Message).where(mine)) or 0
    items = db.scalars(
        select(Message)
        .where(mine)
        .options(selectinload(Message.sources), selectinload(Message.sender))
        .order_by(Message.created_at.desc(), Message.id)
        .limit(limit)
        .offset(offset)
    )
    return list(reversed(list(items))), total


@dataclass(frozen=True)
class Asked:
    """A saved question and everything needed to answer it, also in another thread."""

    conversation_id: uuid.UUID
    question_id: uuid.UUID
    question: str
    viewer: Viewer
    previous: str | None
    context: str
    unresolved_before: int
    # The organisation's categories and unresolved-attempts limit when it was asked (slice 6.4).
    rules: safety.Rules | None = None
    # The person's choice for answers (slice 7.6). "auto": the language of the question.
    language: str = "auto"


# Called with ("delta", text), ("restart", None) or ("working", None) while an answer is written.
Emit = Callable[[str, str | None], None]


def ask(
    db: Session,
    current: CurrentUser,
    conversation: Conversation,
    question: str,
    *,
    replaces: uuid.UUID | None = None,
) -> tuple[Message, Message]:
    """Save the question, find evidence, ask the model, and save the checked reply."""
    asked, message = begin(db, current, conversation, question, replaces=replaces)
    return message, answer(db, asked)


def begin(
    db: Session,
    current: CurrentUser,
    conversation: Conversation,
    question: str,
    *,
    replaces: uuid.UUID | None = None,
) -> tuple[Asked, Message]:
    """Check and save the question, so that it is never lost.

    `replaces` names the latest question, when the user edits it or asks it again. The earlier
    version stays in the conversation, but is no longer sent to the model as context.
    """
    if conversation.status != "active":
        raise conflict(
            "CONVERSATION_ARCHIVED", "This conversation is archived. Restore it to ask more."
        )
    settings = get_settings()
    if len(question) > settings.max_question_chars:
        raise AppError(
            422,
            "QUESTION_TOO_LONG",
            f"Your question is too long. Keep it under {settings.max_question_chars} characters, "
            "or split it into smaller questions.",
            details=[{"field": "content", "max_length": settings.max_question_chars}],
        )
    # Checked before the question is saved, so a refused question is not kept by mistake.
    check_rate_limit(
        "chat",
        str(current.id),
        settings.rate_limit_chat_per_minute,
        "You are asking questions very quickly. Please wait a minute, then send your question "
        "again. It is still in the box.",
    )
    earlier = _all_messages(db, conversation)
    replaced = _replaced_question(earlier, replaces)
    message = Message(
        conversation_id=conversation.id,
        sender_user_id=current.id,
        sender_type="user",
        content=question,
        content_format="text",
        created_at=utcnow(),
        metadata_json={"replaces": str(replaced.id)} if replaced else {},
    )
    db.add(message)
    if replaced is not None:
        db.flush()
        replaced.metadata_json = {**replaced.metadata_json, "superseded_by": str(message.id)}
    turns = history.turns_of(
        earlier, disliked=feedback.negative_answer_ids(db, conversation.id, current.id)
    )
    if conversation.title == "New conversation":
        conversation.title = make_title(question)
    conversation.updated_at = utcnow()
    db.commit()
    asked = Asked(
        conversation_id=conversation.id,
        question_id=message.id,
        question=question,
        viewer=viewer_of(current.user, current.roles),
        previous=history.previous_question(turns),
        context=history.build(
            turns,
            recent_messages=settings.ai_max_context_messages,
            max_chars=settings.ai_max_context_chars,
        ),
        unresolved_before=history.unresolved_streak(turns),
        rules=escalation.ai_rules(db),
        language=current.user.answer_language,
    )
    return asked, message


def answer(db: Session, asked: Asked, emit: Emit | None = None) -> Message:
    """Find evidence, ask the model and save the checked reply.

    If no answer can be produced, the reply is a system message that says so. An answer is never
    invented. `emit` receives the unchecked text while the model writes it; only the saved reply
    has sources.
    """
    started = time.perf_counter()
    chunks: list[RetrievedChunk] = []
    llm = registry.llm()
    try:
        if llm.mode == "not_configured":
            llm.generate("", "")  # raises AINotConfigured with the explanation
        outage.check()
        chunks = retrieve_follow_up(db, asked.question, asked.previous, viewer=asked.viewer)
        db.commit()  # give the database connection back while the model is thinking
        steps = stream_answer(
            asked.question,
            chunks,
            llm,
            history=asked.context,
            unresolved_before=asked.unresolved_before,
            rules=asked.rules,
            language=asked.language,
            live=emit is not None,
        )
        while True:
            try:
                step = next(steps)
            except StopIteration as finished:
                checked: Answer = finished.value
                break
            if emit is None:
                continue
            if isinstance(step, Restart):
                emit("restart", None)
            else:
                emit("delta" if step else "working", step or None)
        outage.worked()
        reply = _answer_message(checked, chunks, llm.mode)
    except AIUnavailable as exc:
        outage.failed(exc)
        logger.warning("No AI answer", extra={"reason": exc.diagnostic or type(exc).__name__})
        kind = "ai_not_configured" if isinstance(exc, AINotConfigured) else "ai_unavailable"
        reply = _notice(kind, f"{exc.message} {_WHAT_NEXT}")
    except (EmbeddingError, VectorStoreError) as exc:
        logger.warning("Knowledge search failed", exc_info=exc)
        reply = _notice("ai_unavailable", f"Company knowledge could not be searched. {_WHAT_NEXT}")

    reply.conversation_id = asked.conversation_id
    reply.created_at = utcnow()
    reply.metadata_json = {
        **reply.metadata_json,
        "question_id": str(asked.question_id),
        "duration_ms": round((time.perf_counter() - started) * 1000),
    }
    db.add(reply)
    article_quality.record_citations(db, (s.knowledge_article_id for s in reply.sources))
    conversation = db.get(Conversation, asked.conversation_id)
    if conversation is not None:
        conversation.updated_at = utcnow()
    db.commit()
    return reply


def _all_messages(db: Session, conversation: Conversation) -> list[Message]:
    return list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at, Message.id)
        )
    )


def _replaced_question(messages: list[Message], replaces: uuid.UUID | None) -> Message | None:
    if replaces is None:
        return None
    questions = [
        m for m in messages if m.sender_type == "user" and not m.metadata_json.get("superseded_by")
    ]
    if not questions or questions[-1].id != replaces:
        raise conflict(
            "NOT_LATEST_QUESTION", "Only your latest question can be edited or asked again."
        )
    return questions[-1]


def _answer_message(answer: Answer, chunks: list[RetrievedChunk], mode: str) -> Message:
    return Message(
        sender_type="assistant",
        content=answer.text,
        metadata_json={
            "evidence_status": answer.evidence_status,
            **answer.facts(),
            "provider": answer.provider,
            "model": answer.model,
            "prompt_version": PROMPT_VERSION,
            "simulated": mode == "simulated",
            "retrieved": [
                {
                    "article_id" if c.article_id else "source_id": str(c.parent_id),
                    "chunk_id": str(c.chunk_id),
                    "score": c.score,
                }
                for c in chunks
            ],
        },
        sources=[
            MessageSource(
                knowledge_source_id=citation.chunk.source_id,
                knowledge_article_id=citation.chunk.article_id,
                chunk_id=citation.chunk.chunk_id,
                citation_number=citation.number,
                source_title=citation.chunk.title,
                page_or_section=citation.chunk.location,
                excerpt=citation.chunk.text,
                relevance_score=citation.chunk.score,
            )
            for citation in answer.citations
        ],
    )


def _notice(kind: str, text: str) -> Message:
    return Message(sender_type="system", content=text, metadata_json={"kind": kind})


def make_title(question: str) -> str:
    text = " ".join(question.split())
    return text if len(text) <= 80 else text[:79].rsplit(" ", 1)[0] + "…"
