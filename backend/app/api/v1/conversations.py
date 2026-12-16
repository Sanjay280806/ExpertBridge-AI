import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import Db, Paging, require
from app.core.permissions import Permission
from app.schemas import AskIn, AskOut, ConversationOut, MessageOut, PageOf
from app.services import conversations
from app.services.auth import CurrentUser

router = APIRouter(prefix="/conversations", tags=["conversations"])
User = Annotated[CurrentUser, Depends(require(Permission.USE_ASSISTANT))]


@router.get("")
def list_conversations(db: Db, current: User, page: Paging) -> PageOf[ConversationOut]:
    items, total = conversations.list_owned(db, current, page.limit, page.offset)
    return PageOf(items=[ConversationOut.model_validate(item) for item in items], total=total)


@router.post("", status_code=201)
def create_conversation(db: Db, current: User) -> ConversationOut:
    return ConversationOut.model_validate(conversations.create(db, current))


@router.get("/{conversation_id}")
def get_conversation(conversation_id: uuid.UUID, db: Db, current: User) -> ConversationOut:
    return ConversationOut.model_validate(conversations.get_owned(db, current, conversation_id))


@router.get("/{conversation_id}/messages")
def list_messages(
    conversation_id: uuid.UUID, db: Db, current: User, page: Paging
) -> PageOf[MessageOut]:
    conversation = conversations.get_owned(db, current, conversation_id)
    items, total = conversations.list_messages(db, conversation, page.limit, page.offset)
    return PageOf(items=[MessageOut.of(item) for item in items], total=total)


@router.post("/{conversation_id}/messages", status_code=201)
def ask(conversation_id: uuid.UUID, body: AskIn, db: Db, current: User) -> AskOut:
    conversation = conversations.get_owned(db, current, conversation_id)
    question, reply = conversations.ask(db, current, conversation, body.content)
    return AskOut(question=MessageOut.of(question), reply=MessageOut.of(reply))
