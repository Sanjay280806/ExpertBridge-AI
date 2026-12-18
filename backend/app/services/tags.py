"""Tags: short free labels, shared by tickets and articles."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Tag


def named(db: Session, names: list[str]) -> list[Tag]:
    """Existing tags are reused. New ones are added; slice 6.4 lets admins tidy them."""
    if not names:
        return []
    # Two people can use the same new tags at the same moment, so a tag that is there is no error.
    # Always added in the same order, because the two could otherwise wait for each other forever.
    rows = [{"name": name} for name in sorted(names)]
    db.execute(insert(Tag).values(rows).on_conflict_do_nothing())
    found = {tag.name: tag for tag in db.scalars(select(Tag).where(Tag.name.in_(names)))}
    return [found[name] for name in names]
