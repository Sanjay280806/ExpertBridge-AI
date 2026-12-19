"""Settings the organisation chooses (slice 5.7). Without a stored value, the default applies."""

from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AppSetting
from app.services import audit
from app.services.auth import CurrentUser

# Before and after confidence checks are collected only where the organisation chooses (spec
# §4.2, D19), so they are off until switched on.
CONFIDENCE_CHECKS = "learning.confidence_checks"
# Anyone may create a junior account themselves only where the organisation chooses (slice 6.1).
SELF_REGISTRATION = "auth.self_registration"
# Escalation (slice 6.4). Until an administrator saves a value, the built-in one applies:
# AI_UNRESOLVED_ATTEMPTS from the environment, normal priority, and no team-lead rights.
UNRESOLVED_ATTEMPTS = "escalation.unresolved_attempts"
DEFAULT_PRIORITY = "tickets.default_priority"
TEAM_LEADS_MANAGE = "escalation.team_leads_manage"
# Advanced routing (slice 7.4). The defaults route tickets as before: no limit, at any hour.
MENTOR_TICKET_LIMIT = "routing.mentor_ticket_limit"
RESPECT_WORKING_HOURS = "routing.respect_working_hours"
# After how many hours a waiting ticket gets a suggestion. Suggestions never move a ticket by
# themselves. 0 turns them off.
SUGGEST_AFTER_HOURS = "routing.suggest_after_hours"
# Privacy (slice 6.7). Days a record is kept; 0 keeps it for ever, which is the default, so no data
# is removed until an administrator chooses a period. Admin access to private content is off (D17).
RETAIN_CONVERSATIONS = "retention.conversation_days"
RETAIN_NOTIFICATIONS = "retention.notification_days"
RETAIN_CLOSED_TICKETS = "retention.closed_ticket_days"
RETAIN_AUDIT = "retention.audit_days"
ADMIN_PRIVATE_ACCESS = "privacy.admin_private_access"
DEFAULTS: dict[str, Any] = {
    CONFIDENCE_CHECKS: False,
    SELF_REGISTRATION: False,
    UNRESOLVED_ATTEMPTS: lambda: get_settings().ai_unresolved_attempts,
    DEFAULT_PRIORITY: "normal",
    TEAM_LEADS_MANAGE: False,
    MENTOR_TICKET_LIMIT: 0,
    RESPECT_WORKING_HOURS: False,
    SUGGEST_AFTER_HOURS: 24,
    RETAIN_CONVERSATIONS: 0,
    RETAIN_NOTIFICATIONS: 0,
    RETAIN_CLOSED_TICKETS: 0,
    RETAIN_AUDIT: 0,
    ADMIN_PRIVATE_ACCESS: False,
}


def get(db: Session, key: str) -> Any:
    row = db.get(AppSetting, key)
    if row is not None:
        return row.value
    default = DEFAULTS[key]
    return default() if callable(default) else default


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
