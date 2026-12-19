"""Sending email over SMTP (slice 7.7). Off until SMTP_HOST and EMAIL_FROM are set.

Two kinds of email:

- Links for invitations and password resets are sent at once and never stored, because only a
  hash of their token may be kept (D22).
- Notifications are marked as `pending` together with the change they are about, and the worker
  sends them. So an email is neither lost when the mail server is away nor sent for a change that
  was not saved.

An email holds only what the notification says, with a link to the application, where access is
checked again. It never holds the text of a reply, a note, a reason or a resolution.
"""

import logging
import smtplib
import ssl
import threading
from datetime import timedelta
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.hooks import after_commit
from app.models import Notification, User, utcnow
from app.services.auth import is_demo_account

logger = logging.getLogger("app.email")
_TIMEOUT_SECONDS = 10
# A notification older than this is no news any more.
_GIVE_UP_AFTER = timedelta(hours=24)

# Where each kind of notification opens. The page checks access.
_PAGES = {
    "ticket": "/tickets/{id}",
    "article": "/articles/{id}",
    "conversation": "/assistant/{id}",
    "learning_module": "/learning/modules/{id}",
    "mentoring_session": "/sessions",
}


class EmailRefused(Exception):
    """The mail server will not deliver this message, so trying again is in vain."""


class EmailUnavailable(Exception):
    """The mail server could not be reached or refused the sign-in."""


def enabled() -> bool:
    settings = get_settings()
    return bool(settings.smtp_host and settings.email_from)


def can_reach(address: str) -> bool:
    """Demo accounts have made-up addresses. They get email only for a local test inbox."""
    return enabled() and (not is_demo_account(address) or get_settings().email_demo_accounts)


def _one_line(text: str) -> str:
    """A line break would end a header, so a ticket title could add headers of its own."""
    return " ".join(text.split())


def send(address: str, subject: str, text: str) -> None:
    settings = get_settings()
    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = address
    message["Subject"] = _one_line(subject)[:200]
    message["Date"] = formatdate()
    domain = parseaddr(settings.email_from)[1].rpartition("@")[2] or None
    message["Message-ID"] = make_msgid(domain=domain)
    message["Auto-Submitted"] = "auto-generated"
    message.set_content(f"{text}\n\n-- \n{settings.app_name}\n")
    context = ssl.create_default_context()
    try:
        if settings.smtp_security == "ssl":
            server = smtplib.SMTP_SSL(
                settings.smtp_host, settings.smtp_port, timeout=_TIMEOUT_SECONDS, context=context
            )
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=_TIMEOUT_SECONDS)
        with server:
            if settings.smtp_security == "starttls":
                server.starttls(context=context)
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            server.send_message(message)
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPDataError) as exc:
        raise EmailRefused from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise EmailUnavailable from exc


def address_of(path: str) -> str:
    return f"{get_settings().frontend_url.rstrip('/')}{path}"


# --- Links: sent now, never stored --------------------------------------------------------------


def _hours(hours: int) -> str:
    return "1 hour" if hours == 1 else f"{hours} hours"


def send_invitation(address: str, name: str, invited_by: str, link: str) -> bool:
    """Whether it was sent. If not, the administrator passes the link on, as without email."""
    settings = get_settings()
    return _try(
        address,
        f"Your invitation to {settings.app_name}",
        f"Hello {_one_line(name)},\n\n"
        f"{_one_line(invited_by)} invited you to {settings.app_name}. "
        "Choose your password here:\n\n"
        f"{address_of(link)}\n\n"
        f"The link works once, for {_hours(settings.invitation_expire_hours)}.",
    )


def send_reset_link(address: str, name: str, link: str) -> bool:
    settings = get_settings()
    return _try(
        address,
        "Choose a new password",
        f"Hello {_one_line(name)},\n\n"
        f"Choose a new password for {settings.app_name} here:\n\n"
        f"{address_of(link)}\n\n"
        f"The link works once, for {_hours(settings.password_reset_expire_hours)}. If you did not "
        "ask for it, you can ignore this email: your password stays as it is.",
    )


def _try(address: str, subject: str, text: str) -> bool:
    if not can_reach(address):
        return False
    try:
        send(address, subject, text)
    except (EmailRefused, EmailUnavailable) as exc:
        # Neither the address nor the link is logged.
        logger.warning("An email could not be sent", extra={"reason": type(exc.__cause__).__name__})
        return False
    return True


def in_background(work, *args) -> None:
    """So that the time an answer takes does not show whether an account exists."""
    threading.Thread(target=work, args=args, name="email", daemon=True).start()


# --- Notifications: sent by the worker -----------------------------------------------------------


def send_soon(db: Session) -> None:
    """Asks the worker to send what is pending, once this change is saved. Without the queue, the
    worker's next regular round sends it."""

    def work() -> None:
        from app.workers.queue import QueueUnavailable, enqueue_emails

        try:
            enqueue_emails()
        except QueueUnavailable:
            logger.info("The queue is away; email waits for the next round")

    after_commit(db, "email", work)


def _text(notification: Notification, name: str) -> str:
    page = _PAGES.get(notification.target_type, "/notifications").format(id=notification.target_id)
    return (
        f"Hello {_one_line(name)},\n\n{notification.title}\n\n{notification.body}\n\n"
        f"Open it: {address_of(page)}\n\n"
        f"Choose what you get by email: {address_of('/notifications')}"
    )


def send_pending(db: Session, limit: int = 100) -> int:
    """One by one, each locked and saved on its own, so that two workers never send the same one
    and a stop in the middle repeats at most one. Stops when the mail server is away."""
    if not enabled():
        return 0
    sent = 0
    for _ in range(limit):
        notification = db.scalar(
            select(Notification)
            .where(Notification.email_status == "pending")
            .order_by(Notification.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if notification is None:
            break
        user = db.get(User, notification.recipient_user_id)
        too_old = notification.created_at < utcnow() - _GIVE_UP_AFTER
        if user is None or not user.is_active or not can_reach(user.email) or too_old:
            notification.email_status = "failed"
            db.commit()
            continue
        try:
            send(user.email, notification.title, _text(notification, user.name))
        except EmailRefused:
            notification.email_status = "failed"
        except EmailUnavailable as exc:
            db.rollback()
            logger.warning(
                "The mail server is not available; email waits",
                extra={"reason": type(exc.__cause__).__name__},
            )
            break
        else:
            notification.email_status = "sent"
            sent += 1
        db.commit()
    db.rollback()
    return sent
