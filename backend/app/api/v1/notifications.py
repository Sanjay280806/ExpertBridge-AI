"""Your own notifications and preferences. Open pages ask for the unread count again and again, so
that request is a single small query."""

import uuid

from fastapi import APIRouter

from app.api.deps import Db, Paging, SignedIn
from app.schemas import (
    MarkedRead,
    NotificationOut,
    NotificationPage,
    NotificationPreferenceOut,
    NotificationPreferencesIn,
    UnreadCount,
)
from app.services import notifications

router = APIRouter(tags=["notifications"])


@router.get("/notifications")
def list_notifications(
    db: Db, current: SignedIn, page: Paging, unread_only: bool = False
) -> NotificationPage:
    """Newest first. `total` follows the filter; `unread` is always every unread one."""
    items, total = notifications.list_own(
        db, current, page.limit, page.offset, unread_only=unread_only
    )
    return NotificationPage(
        items=[NotificationOut.model_validate(item) for item in items],
        total=total,
        unread=notifications.unread_count(db, current),
    )


@router.get("/notifications/unread-count")
def unread_count(db: Db, current: SignedIn) -> UnreadCount:
    return UnreadCount(unread=notifications.unread_count(db, current))


@router.post("/notifications/read-all")
def mark_all_read(db: Db, current: SignedIn) -> MarkedRead:
    return MarkedRead(updated=notifications.mark_all_read(db, current))


@router.post("/notifications/{notification_id}/read")
def mark_read(notification_id: uuid.UUID, db: Db, current: SignedIn) -> NotificationOut:
    return NotificationOut.model_validate(notifications.mark_read(db, current, notification_id))


@router.get("/notification-preferences")
def get_preferences(db: Db, current: SignedIn) -> list[NotificationPreferenceOut]:
    """Every type, on unless you switched it off."""
    return [
        NotificationPreferenceOut.model_validate(item)
        for item in notifications.preferences(db, current)
    ]


@router.patch("/notification-preferences")
def change_preferences(
    body: NotificationPreferencesIn, db: Db, current: SignedIn
) -> list[NotificationPreferenceOut]:
    """Changes only the types sent, for notifications from now on. `email` says which are also
    sent by email; a type that is off is not sent by email either."""
    return [
        NotificationPreferenceOut.model_validate(item)
        for item in notifications.set_preferences(db, current, body.preferences, body.email)
    ]
