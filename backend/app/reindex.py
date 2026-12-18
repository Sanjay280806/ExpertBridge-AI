"""Prepares every processed document and approved article again for the current search model.

Run this after changing EMBEDDING_MODEL. Each search model keeps its own search index, so until
then the AI finds nothing in documents and articles that were added before the change.

    docker compose exec backend python -m app.reindex
"""

import argparse
import sys
from functools import partial

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import session_scope
from app.models import KnowledgeArticle, KnowledgeSource
from app.services.ingestion import articles
from app.services.ingestion.service import reindex


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.reindex", description=__doc__)
    parser.parse_args(argv or [])

    print(f"Search model: {get_settings().embedding_model}")
    failed = 0
    with session_scope() as db:
        sources = db.scalars(
            select(KnowledgeSource)
            .where(KnowledgeSource.status == "indexed")
            .order_by(KnowledgeSource.uploaded_at, KnowledgeSource.id)
        ).all()
        approved = db.execute(
            select(KnowledgeArticle.id, KnowledgeArticle.title)
            .where(KnowledgeArticle.status == "approved")
            .order_by(KnowledgeArticle.created_at, KnowledgeArticle.id)
        ).all()
        jobs = [(source.title, partial(reindex, db, source)) for source in sources]
        jobs += [
            (f"{title} (article)", partial(articles.reindex, db, id_)) for id_, title in approved
        ]
        for number, (title, prepare) in enumerate(jobs, start=1):
            label = f"{number}/{len(jobs)} {title}"
            try:
                count = prepare()
            except Exception as exc:  # reported, and the next one is tried
                failed += 1
                print(f"{label}: failed ({type(exc).__name__})")
            else:
                print(f"{label}: {count} passages")

    print(f"\nDone: {len(jobs) - failed} prepared, {failed} failed.")
    if failed:
        print("Run the command again to retry what failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
