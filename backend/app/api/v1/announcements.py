"""Announcements (slice 6.5). Everyone reads them; administrators write them."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import Db, SignedIn, require
from app.core.permissions import Permission
from app.schemas import AnnouncementAdminOut, AnnouncementIn, AnnouncementOut, AnnouncementPatch
from app.services import announcements
from app.services.auth import CurrentUser

router = APIRouter(tags=["announcements"])
Manager = Annotated[CurrentUser, Depends(require(Permission.MANAGE_ANNOUNCEMENTS))]


def _admin(item) -> AnnouncementAdminOut:
    return AnnouncementAdminOut.of_admin(item, announcements.status_of(item))


@router.get("/announcements")
def showing(db: Db, _: SignedIn) -> list[AnnouncementOut]:
    """The announcements showing now, newest first. Also part of `GET /dashboard`."""
    return [AnnouncementOut.of(item) for item in announcements.current(db)]


@router.get("/admin/announcements")
def every(db: Db, _: Manager) -> list[AnnouncementAdminOut]:
    """Scheduled, showing, ended and withdrawn ones."""
    return [_admin(item) for item in announcements.every(db)]


@router.post("/admin/announcements", status_code=status.HTTP_201_CREATED)
def create(body: AnnouncementIn, db: Db, current: Manager) -> AnnouncementAdminOut:
    """Starting now sends a notification to everyone at once; a later start is sent then."""
    item = announcements.create(db, current, **body.model_dump())
    db.refresh(item)
    return _admin(item)


@router.patch("/admin/announcements/{announcement_id}")
def change(
    announcement_id: uuid.UUID, body: AnnouncementPatch, db: Db, current: Manager
) -> AnnouncementAdminOut:
    item = announcements.update(db, current, announcement_id, body.model_dump(exclude_unset=True))
    db.refresh(item)
    return _admin(item)


@router.post("/admin/announcements/{announcement_id}/withdraw")
def withdraw(announcement_id: uuid.UUID, db: Db, current: Manager) -> AnnouncementAdminOut:
    """Hides it at once. Notifications already sent stay, and open the home page."""
    item = announcements.withdraw(db, current, announcement_id)
    db.refresh(item)
    return _admin(item)
