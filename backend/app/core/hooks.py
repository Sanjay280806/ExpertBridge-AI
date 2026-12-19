"""Work that may start only once a change is really saved, such as telling open pages (slice 7.2)
or sending email (slice 7.7). Nothing runs when the change is rolled back.

The work must not use the database session it was registered on: that session is between two
transactions at that moment. A problem in it is logged and never reaches the user, because the
change itself is already saved.
"""

import logging
from collections.abc import Callable, Hashable

from sqlalchemy import event
from sqlalchemy.orm import Session

logger = logging.getLogger("app.hooks")
_KEY = "after_commit"


def after_commit(db: Session, key: Hashable, work: Callable[[], None]) -> None:
    """Runs `work` after the next commit. The same key replaces earlier work with that key."""
    db.info.setdefault(_KEY, {})[key] = work


@event.listens_for(Session, "after_commit")
def _run(db: Session) -> None:
    if db.in_nested_transaction():  # only a savepoint was released
        return
    for work in db.info.pop(_KEY, {}).values():
        try:
            work()
        except Exception:
            logger.warning("Work after saving a change failed", exc_info=True)


@event.listens_for(Session, "after_rollback")
def _forget(db: Session) -> None:
    db.info.pop(_KEY, None)
