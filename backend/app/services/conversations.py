"""Private conversations between one employee and the AI assistant."""

import logging
import time
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import not_found
from app.models import Conversation, Message, MessageSource, utcnow
from app.services import registry
from app.services.ai.answering import PROMPT_VERSION, Answer, answer_question
from app.services.ai.provider import AINotConfigured, AIUnavailable
from app.services.auth import CurrentUser
from app.services.rag.embeddings import EmbeddingError
from app.services.rag.retrieval import RetrievedChunk, retrieve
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
    db: Session, current: CurrentUser, limit: int, offset: int
) -> tuple[list[Conversation], int]:
    mine = (Conversation.owner_user_id == current.id, Conversation.status == "active")
    total = db.scalar(select(func.count()).select_from(Conversation).where(*mine)) or 0
    items = db.scalars(
        select(Conversation)
        .where(*mine)
        .order_by(Conversation.updated_at.desc(), Conversation.id)
        .limit(limit)
        .offset(offset)
    )
    return list(items), total


def create(db: Session, current: CurrentUser) -> Conversation:
    conversation = Conversation(owner_user_id=current.id, title="New conversation")
    db.add(conversation)
    db.commit()
    return conversation


def list_messages(
    db: Session, conversation: Conversation, limit: int, offset: int
) -> tuple[list[Message], int]:
    """Newest page first in paging, oldest first inside the page."""
    mine = Message.conversation_id == conversation.id
    total = db.scalar(select(func.count()).select_from(Message).where(mine)) or 0
    items = db.scalars(
        select(Message)
        .where(mine)
        .options(selectinload(Message.sources))
        .order_by(Message.created_at.desc(), Message.id)
        .limit(limit)
        .offset(offset)
    )
    return list(reversed(list(items))), total


def ask(
    db: Session, current: CurrentUser, conversation: Conversation, question: str
) -> tuple[Message, Message]:
    """Save the question, find evidence, ask the model, and save the checked reply.

    The question is saved first, so it is never lost. If no answer can be produced, the reply is
    a system message that says so. An answer is never invented.
    """
    asked = Message(
        conversation_id=conversation.id,
        sender_user_id=current.id,
        sender_type="user",
        content=question,
        content_format="text",
        created_at=utcnow(),
    )
    db.add(asked)
    if conversation.title == "New conversation":
        conversation.title = make_title(question)
    conversation.updated_at = utcnow()
    db.commit()

    started = time.perf_counter()
    chunks: list[RetrievedChunk] = []
    llm = registry.llm()
    try:
        if llm.mode == "not_configured":
            llm.generate("", "")  # raises AINotConfigured with the explanation
        chunks = retrieve(db, question)
        db.commit()  # give the database connection back while the model is thinking
        reply = _answer_message(answer_question(question, chunks, llm), chunks, llm.mode)
    except AIUnavailable as exc:
        logger.warning("No AI answer", extra={"reason": exc.diagnostic or type(exc).__name__})
        kind = "ai_not_configured" if isinstance(exc, AINotConfigured) else "ai_unavailable"
        reply = _notice(kind, f"{exc.message} {_WHAT_NEXT}")
    except (EmbeddingError, VectorStoreError) as exc:
        logger.warning("Knowledge search failed", exc_info=exc)
        reply = _notice("ai_unavailable", f"Company knowledge could not be searched. {_WHAT_NEXT}")

    reply.conversation_id = conversation.id
    reply.created_at = utcnow()
    reply.metadata_json = {
        **reply.metadata_json,
        "question_id": str(asked.id),
        "duration_ms": round((time.perf_counter() - started) * 1000),
    }
    db.add(reply)
    conversation.updated_at = utcnow()
    db.commit()
    return asked, reply


def _answer_message(answer: Answer, chunks: list[RetrievedChunk], mode: str) -> Message:
    return Message(
        sender_type="assistant",
        content=answer.text,
        metadata_json={
            "evidence_status": answer.evidence_status,
            "provider": answer.provider,
            "model": answer.model,
            "prompt_version": PROMPT_VERSION,
            "simulated": mode == "simulated",
            "retrieved": [
                {"source_id": str(c.source_id), "chunk_id": str(c.chunk_id), "score": c.score}
                for c in chunks
            ],
        },
        sources=[
            MessageSource(
                knowledge_source_id=citation.chunk.source_id,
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
