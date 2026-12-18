import json
import logging
import queue
import threading
import time
import uuid
from collections.abc import Iterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.api.deps import Db, Paging, require
from app.core.db import session_scope
from app.core.permissions import Permission
from app.schemas import (
    AskIn,
    AskOut,
    ConversationDetail,
    ConversationOut,
    ConversationUpdate,
    LinkedTicket,
    MessageOut,
    PageOf,
)
from app.services import conversations, feedback
from app.services.auth import CurrentUser
from app.services.tickets import reviews

logger = logging.getLogger("app.conversations")
router = APIRouter(prefix="/conversations", tags=["conversations"])
# While the model reasons, a comment line keeps proxies from closing the quiet connection.
_KEEP_ALIVE_SECONDS = 15
User = Annotated[CurrentUser, Depends(require(Permission.USE_ASSISTANT))]


@router.get("")
def list_conversations(
    db: Db,
    current: User,
    page: Paging,
    status: Literal["active", "archived"] = "active",
    search: Annotated[str | None, Query(max_length=100)] = None,
) -> PageOf[ConversationOut]:
    items, total = conversations.list_owned(
        db, current, page.limit, page.offset, status=status, search=(search or "").strip() or None
    )
    return PageOf(items=conversations.summaries(db, items), total=total)


@router.post("", status_code=201)
def create_conversation(db: Db, current: User) -> ConversationOut:
    return ConversationOut.model_validate(conversations.create(db, current))


def _detail(db, current: CurrentUser, conversation) -> ConversationDetail:
    """With the owner's tickets from it, so the chat can show their current status."""
    linked = conversations.linked_tickets(db, current, conversation)
    return ConversationDetail(
        **conversations.summaries(db, [conversation])[0].model_dump(),
        tickets=[LinkedTicket.model_validate(ticket) for ticket in linked],
    )


@router.get("/{conversation_id}")
def get_conversation(conversation_id: uuid.UUID, db: Db, current: User) -> ConversationDetail:
    return _detail(db, current, conversations.get_owned(db, current, conversation_id))


@router.patch("/{conversation_id}")
def update_conversation(
    conversation_id: uuid.UUID, body: ConversationUpdate, db: Db, current: User
) -> ConversationDetail:
    """Rename, archive or restore. Only the owner can, like every other conversation action."""
    conversation = conversations.get_owned(db, current, conversation_id)
    conversations.update(db, conversation, title=body.title, status=body.status)
    return _detail(db, current, conversation)


@router.get("/{conversation_id}/messages")
def list_messages(
    conversation_id: uuid.UUID, db: Db, current: User, page: Paging
) -> PageOf[MessageOut]:
    conversation = conversations.get_owned(db, current, conversation_id)
    items, total = conversations.list_messages(db, conversation, page.limit, page.offset)
    answers = [item.id for item in items if item.sender_type == "assistant"]
    ratings, reports = feedback.mine(db, current, answers)
    # Mentors' reviews from the owner's own tickets, for the whole page at once (slice 3.7).
    reviewed = reviews.latest_for_owner(db, current.id, answers)
    return PageOf(
        items=[
            MessageOut.of(item, ratings.get(item.id), reports.get(item.id), reviewed.get(item.id))
            for item in items
        ],
        total=total,
    )


@router.post("/{conversation_id}/messages", status_code=201)
def ask(conversation_id: uuid.UUID, body: AskIn, db: Db, current: User) -> AskOut:
    conversation = conversations.get_owned(db, current, conversation_id)
    question, reply = conversations.ask(
        db, current, conversation, body.content, replaces=body.replaces
    )
    return AskOut(question=MessageOut.of(question), reply=MessageOut.of(reply))


@router.post("/{conversation_id}/messages/stream")
def ask_streaming(
    conversation_id: uuid.UUID, body: AskIn, db: Db, current: User
) -> StreamingResponse:
    """Like asking, but the answer arrives as Server-Sent Events while the model writes it.

    Events: `question` (the saved question), `delta` (more unchecked answer text, without
    clickable sources), `restart` (forget the text so far), and finally `reply` (the checked
    answer with its sources) or `failed`. Errors in the request itself, such as an archived
    conversation, are normal error responses before the stream starts.

    The answer is written in its own thread, so it is saved even if the browser goes away.
    """
    conversation = conversations.get_owned(db, current, conversation_id)
    asked, question = conversations.begin(
        db, current, conversation, body.content, replaces=body.replaces
    )
    first = MessageOut.of(question).model_dump(mode="json")
    events: queue.Queue[tuple[str, object]] = queue.Queue()

    def work() -> None:
        try:
            with session_scope() as session:
                reply = conversations.answer(
                    session, asked, lambda kind, text: events.put((kind, text))
                )
                events.put(("reply", MessageOut.of(reply).model_dump(mode="json")))
        except Exception:
            logger.exception("Streamed answer failed")
            events.put(("failed", None))

    threading.Thread(target=work, name="answer", daemon=True).start()

    def stream() -> Iterator[str]:
        yield _event("question", first)
        last_write = time.monotonic()
        while True:
            try:
                kind, data = events.get(timeout=_KEEP_ALIVE_SECONDS)
            except queue.Empty:
                kind, data = "working", None
            if kind == "working":
                if time.monotonic() - last_write >= _KEEP_ALIVE_SECONDS:
                    last_write = time.monotonic()
                    yield ": still working\n\n"
                continue
            last_write = time.monotonic()
            if kind == "delta":
                yield _event("delta", {"text": data})
            elif kind == "restart":
                yield _event("restart", {})
            elif kind == "reply":
                yield _event("reply", data)
                return
            else:
                yield _event(
                    "failed", {"message": "The answer could not be saved. Please try again."}
                )
                return

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        # no-transform stops compression, which would hold the events back.
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


def _event(name: str, data: object) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
