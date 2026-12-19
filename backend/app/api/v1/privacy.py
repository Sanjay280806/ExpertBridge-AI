"""Privacy and retention (slice 6.7). Administrators only."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.deps import Db, require
from app.core.permissions import Permission
from app.models import Message, User
from app.schemas import (
    Person,
    PrivacyPolicyIn,
    PrivacyPolicyOut,
    PrivateConversationOut,
    RetentionCountsOut,
)
from app.services import privacy
from app.services.auth import CurrentUser

router = APIRouter(prefix="/admin", tags=["privacy"])
Officer = Annotated[CurrentUser, Depends(require(Permission.MANAGE_PRIVACY))]


@router.get("/privacy")
def get_policy(db: Db, _: Officer) -> PrivacyPolicyOut:
    return PrivacyPolicyOut(**privacy.policy(db))


@router.put("/privacy")
def put_policy(body: PrivacyPolicyIn, db: Db, current: Officer) -> PrivacyPolicyOut:
    """Only the fields sent change; each change is audited. The job applies new periods on its
    next daily run."""
    return PrivacyPolicyOut(
        **privacy.change_policy(db, current, body.model_dump(exclude_unset=True))
    )


@router.get("/privacy/retention-preview")
def preview(db: Db, _: Officer) -> RetentionCountsOut:
    """What the next run would remove or anonymise. Changes nothing."""
    return RetentionCountsOut(dry_run=True, **privacy.run_retention(db, dry_run=True))


@router.post("/privacy/retention-run")
def run_now(db: Db, current: Officer) -> RetentionCountsOut:
    """Runs the job now instead of waiting for the daily run. With every period at 0 it removes
    nothing."""
    counts = privacy.run_retention(db, dry_run=False, actor_id=current.id)
    return RetentionCountsOut(dry_run=False, **counts)


@router.get("/conversations/{conversation_id}")
def open_conversation(
    conversation_id: uuid.UUID, db: Db, current: Officer
) -> PrivateConversationOut:
    """Someone else's conversation, read-only. Refused with `403 PRIVATE_CONTENT_LOCKED` under the
    default policy (D17); every opening is audited."""
    conversation = privacy.open_private_conversation(db, current, conversation_id)
    owner = db.get(User, conversation.owner_user_id)
    messages = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at)
    )
    return PrivateConversationOut(
        id=conversation.id,
        title=conversation.title,
        owner=Person.model_validate(owner),
        created_at=conversation.created_at,
        messages=[
            {"sender_type": m.sender_type, "content": m.content, "created_at": m.created_at}
            for m in messages
        ],
    )
