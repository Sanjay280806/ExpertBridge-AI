"""Your own profile (spec §7.1, slice 5.2).

People change only their own name, email, job title, experience level, onboarding date and
picture. Roles, department, team and whether an account is active are set by an administrator.
"""

import re
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from typing import BinaryIO
from zoneinfo import available_timezones

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, conflict, not_found
from app.core.security import verify_password
from app.models import User
from app.services import audit, registry
from app.services.auth import CurrentUser, is_demo_account

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

AVATAR_MAX_BYTES = 1024 * 1024
AVATAR_MAX_PIXELS = 4096  # on each side, before shrinking
AVATAR_SIZE = 512  # the largest side that is kept
AVATAR_FOLDER = "avatars"
_IMAGE_SIGNATURES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")


@dataclass(frozen=True)
class Changes:
    """Only the fields that were sent. `None` clears an optional field."""

    fields: dict[str, object]
    current_password: str | None = None


def _locked(db: Session, current: CurrentUser) -> User:
    """The signed-in user's row, locked so that two changes at once cannot mix."""
    user = db.get(User, current.id, with_for_update=True)
    if user is None:
        raise not_found("account")
    return user


def update(db: Session, current: CurrentUser, changes: Changes) -> User:
    user = _locked(db, current)
    fields = dict(changes.fields)
    if "email" in fields:
        email = str(fields["email"]).strip().lower()
        if email == user.email:
            del fields["email"]
        else:
            _check_new_email(db, user, email, changes.current_password)
            fields["email"] = email
    changed = sorted(name for name, value in fields.items() if getattr(user, name) != value)
    for name in changed:
        setattr(user, name, fields[name])
    if changed:
        # Field names only: the values may be private.
        audit.record(db, "user.profile_updated", "user", user.id, user.id, fields=changed)
    db.commit()
    db.refresh(user)
    return user


def _check_new_email(db: Session, user: User, email: str, password: str | None) -> None:
    if is_demo_account(user.email):
        raise AppError(
            403,
            "DEMO_EMAIL_FIXED",
            "Demo accounts keep their email, so that the sign-in details stay correct.",
        )
    if is_demo_account(email):
        raise _invalid("email", "This address is reserved for demo accounts.")
    if not password or not verify_password(password, user.password_hash):
        raise _invalid("current_password", "Enter your current password to change your email.")
    taken = db.scalar(select(func.count()).where(User.email == email, User.id != user.id))
    if taken:
        raise conflict("EMAIL_TAKEN", "Another account already uses this email.")


def _invalid(field: str, message: str) -> AppError:
    return AppError(422, "VALIDATION_ERROR", message, [{"field": field, "message": message}])


def valid_onboarding_date(value: date | None) -> date | None:
    """Not before 1990, and at most one year ahead: a start date can be planned."""
    if value is None:
        return None
    today = date.today()
    if value.year < 1990 or value > today.replace(year=today.year + 1):
        raise ValueError("Choose a date from 1990 up to one year from today.")
    return value


def valid_time_zone(name: str) -> bool:
    return name in _zones()


@lru_cache
def _zones() -> frozenset[str]:
    return frozenset(available_timezones())


# --- Picture -----------------------------------------------------------------------------------


def _avatar_error(message: str) -> AppError:
    return AppError(422, "FILE_UNREADABLE", message, [{"field": "file", "message": message}])


def clean_avatar(stream: BinaryIO) -> bytes:
    """Returns a new PNG of at most 512 pixels a side.

    Drawing the picture again leaves out everything else in the file, such as the place where a
    photo was taken. Only PNG and JPEG are accepted, checked by content, not by name.
    """
    import pymupdf

    data = stream.read(AVATAR_MAX_BYTES + 1)
    if len(data) > AVATAR_MAX_BYTES:
        raise AppError(413, "FILE_TOO_LARGE", "This picture is larger than the 1 MB limit.")
    if not data.startswith(_IMAGE_SIGNATURES):
        raise AppError(
            415, "UNSUPPORTED_FILE_TYPE", "This file type is not supported. Please use PNG or JPEG."
        )
    # Checked before the picture is decoded: a small file can unpack to gigabytes.
    size = image_size(data)
    if size is None:
        raise _avatar_error("This picture could not be read.")
    if max(size) > AVATAR_MAX_PIXELS:
        raise _avatar_error(f"This picture is larger than {AVATAR_MAX_PIXELS} pixels a side.")
    pymupdf.TOOLS.mupdf_display_errors(False)
    try:
        picture = pymupdf.Pixmap(data)
    except Exception as exc:
        raise _avatar_error("This picture could not be read.") from exc
    if picture.colorspace is None or picture.colorspace.n != 3:
        picture = pymupdf.Pixmap(pymupdf.csRGB, picture)
    while max(picture.width, picture.height) > AVATAR_SIZE:
        picture.shrink(1)
    return picture.tobytes("png")


# JPEG markers that start a frame and give its size. C4, C8 and CC are other tables.
_JPEG_FRAMES = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def image_size(data: bytes) -> tuple[int, int] | None:
    """Width and height from the file header, without decoding. `None` when it is damaged."""
    if data.startswith(_IMAGE_SIGNATURES[0]):
        if len(data) < 24 or data[12:16] != b"IHDR":
            return None
        return int.from_bytes(data[16:20]), int.from_bytes(data[20:24])
    position = 2
    while position + 4 <= len(data):
        if data[position] != 0xFF:
            return None
        marker = data[position + 1]
        if marker == 0xFF:  # padding
            position += 1
            continue
        length = int.from_bytes(data[position + 2 : position + 4])
        if marker in _JPEG_FRAMES:
            if position + 9 > len(data):
                return None
            height = int.from_bytes(data[position + 5 : position + 7])
            width = int.from_bytes(data[position + 7 : position + 9])
            return width, height
        if length < 2:
            return None
        position += 2 + length
    return None


def set_avatar(db: Session, current: CurrentUser, stream: BinaryIO) -> User:
    png = clean_avatar(stream)
    user = _locked(db, current)
    storage = registry.storage()
    old, user.avatar_key = user.avatar_key, storage.save(AVATAR_FOLDER, "png", png)
    audit.record(db, "user.avatar_changed", "user", user.id, user.id)
    db.commit()
    if old:
        storage.delete(old)
    db.refresh(user)
    return user


def remove_avatar(db: Session, current: CurrentUser) -> User:
    user = _locked(db, current)
    old, user.avatar_key = user.avatar_key, None
    if old:
        audit.record(db, "user.avatar_removed", "user", user.id, user.id)
    db.commit()
    if old:
        registry.storage().delete(old)
    db.refresh(user)
    return user


def read_avatar(user: User) -> bytes | None:
    if not user.avatar_key:
        return None
    try:
        return registry.storage().read(user.avatar_key)
    except FileNotFoundError:
        return None
