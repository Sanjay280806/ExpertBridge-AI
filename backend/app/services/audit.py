import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog


def record(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    **facts: Any,
) -> None:
    """Add an audit entry to the current transaction, so it is saved with the change itself.

    Pass IDs and small facts only. Never pass message text, passwords or document content.
    """
    db.add(
        AuditLog(
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            actor_user_id=actor_id,
            metadata_json=facts,
        )
    )
