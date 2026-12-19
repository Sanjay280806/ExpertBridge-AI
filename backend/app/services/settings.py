"""Settings the organisation chooses (slice 5.7). Without a stored value, the default applies."""

from typing import Any

from sqlalchemy.orm import Session

from app.models import AppSetting
from app.services import audit
from app.services.auth import CurrentUser

# Before and after confidence checks are collected only where the organisation chooses (spec
# §4.2, D19), so they are off until switched on.
CONFIDENCE_CHECKS = "learning.confidence_checks"
# Anyone may create a junior account themselves only where the organisation chooses (slice 6.1).
SELF_REGISTRATION = "auth.self_registration"
DEFAULTS: dict[str, Any] = {CONFIDENCE_CHECKS: False, SELF_REGISTRATION: False}


def get(db: Session, key: str) -> Any:
    row = db.get(AppSetting, key)
    return DEFAULTS[key] if row is None else row.value


def put(db: Session, current: CurrentUser, key: str, value: Any) -> None:
    if key not in DEFAULTS:
        raise KeyError(key)
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value, updated_by_user_id=current.id))
    else:
        row.value = value
        row.updated_by_user_id = current.id
    audit.record(db, "settings.changed", "setting", None, current.id, key=key, value=value)
    db.commit()
