"""Adds fictional demo accounts and documents. Safe to run again. Refused in production.

Run with: docker compose exec backend python -m app.seed
Also the knowledge base: docker compose exec backend python -m app.seed --knowledge-base
"""

import argparse
import sys
import time
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import DEMO_DOMAIN, get_settings
from app.core.db import session_scope
from app.core.permissions import ROLE_DESCRIPTIONS, RoleName
from app.core.security import hash_password
from app.models import KnowledgeSource, Role, User, UserRole
from app.services import audit, knowledge
from app.services.files import check_text_upload
from app.workers import queue

DEMO_PASSWORD = "ExpertBridge-demo-1"  # noqa: S105 - local demo only, documented in the README
DEMO_DOCUMENT_NOTE = "Fictional demo document"
SAMPLE_DOCUMENTS = Path("/srv/data/sample_documents")
# Optional, larger set of fictional documents. Not loaded by default, because it covers topics
# that the presentation (guide.md) and the browser tests use as "not enough evidence" questions.
KNOWLEDGE_BASE = Path("/srv/data/knowledge_base")

# (email name, full name, job title, experience level, role)
DEMO_USERS = [
    ("admin", "Priya Raman", "Platform Administrator", "Senior", RoleName.ADMIN),
    ("reviewer", "Daniel Okafor", "Engineering Team Lead", "Lead", RoleName.REVIEWER),
    ("mentor1", "Meera Iyer", "Senior Backend Engineer", "Senior", RoleName.MENTOR),
    ("mentor2", "Tomas Silva", "Senior Frontend Engineer", "Senior", RoleName.MENTOR),
    ("junior1", "Arun Kumar", "Graduate Developer", "New graduate", RoleName.JUNIOR),
    ("junior2", "Lena Fischer", "Junior Developer", "One year", RoleName.JUNIOR),
    ("junior3", "Sam Carter", "Developer Intern", "Intern", RoleName.JUNIOR),
]


def seed_roles(db: Session) -> dict[str, Role]:
    roles = {role.name: role for role in db.scalars(select(Role))}
    for name, description in ROLE_DESCRIPTIONS.items():
        if name not in roles:
            roles[name] = Role(name=name, description=description)
            db.add(roles[name])
    db.flush()
    return roles


def seed_users(db: Session) -> dict[str, User]:
    roles = seed_roles(db)
    users: dict[str, User] = {}
    admin_id: uuid.UUID | None = None
    for key, name, job_title, level, role in DEMO_USERS:
        email = f"{key}@{DEMO_DOMAIN}"
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(
                name=name,
                email=email,
                job_title=job_title,
                experience_level=level,
                password_hash=hash_password(DEMO_PASSWORD),
            )
            db.add(user)
            db.flush()
            admin_id = admin_id or user.id
            db.add(UserRole(user_id=user.id, role_id=roles[role].id, assigned_by=admin_id))
            audit.record(db, "user.seeded", "user", user.id, None, role=role)
        admin_id = admin_id or user.id
        users[key] = user
    db.commit()
    return users


def seed_documents(db: Session, owner_id: uuid.UUID, folder: Path) -> list[uuid.UUID]:
    """Uses the same upload and ingestion steps as a real document."""
    settings = get_settings()
    ids = []
    for path in sorted(folder.glob("*.md")):
        existing = db.scalar(
            select(KnowledgeSource).where(
                KnowledgeSource.file_name == path.name,
                KnowledgeSource.description == DEMO_DOCUMENT_NOTE,
            )
        )
        if existing is None:
            with path.open("rb") as stream:
                file = check_text_upload(path.name, stream, ["md"], settings.max_upload_bytes)
            title = file.data.decode("utf-8").splitlines()[0].lstrip("# ").strip()
            existing = knowledge.add_source(db, owner_id, file, title, DEMO_DOCUMENT_NOTE)
        elif existing.status != "indexed":
            # Forget the earlier result first. Otherwise it would be reported as the new one.
            existing.status = "pending"
            existing.error_message = None
            db.commit()
            queue.enqueue_ingestion(existing.id)
        ids.append(existing.id)
    return ids


def approve_when_indexed(
    db: Session, owner_id: uuid.UUID, ids: list[uuid.UUID], timeout: float
) -> bool:
    """Waits for the worker. The first run also downloads the search model."""
    deadline = time.monotonic() + timeout
    waiting = set(ids)
    while waiting and time.monotonic() < deadline:
        for source_id in list(waiting):
            source = db.get(KnowledgeSource, source_id, populate_existing=True)
            if source.status == "indexed":
                knowledge.approve(db, owner_id, source_id)
                print(f"  ready: {source.title}")
                waiting.discard(source_id)
            elif source.status == "failed" and source.error_message:
                print(f"  failed: {source.title}: {source.error_message}")
                waiting.discard(source_id)
                deadline = 0
        db.rollback()  # end the read transaction, so that the next look sees new data
        if waiting and deadline:
            time.sleep(2)
    return not waiting and bool(deadline)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Adds fictional demo accounts and documents.")
    parser.add_argument(
        "--knowledge-base",
        action="store_true",
        help=f"also add the documents in {KNOWLEDGE_BASE}",
    )
    args = parser.parse_args(argv or [])
    if get_settings().is_production:
        print("Demo data is not allowed in production.", file=sys.stderr)
        return 1
    folders = [SAMPLE_DOCUMENTS, KNOWLEDGE_BASE] if args.knowledge_base else [SAMPLE_DOCUMENTS]
    with session_scope() as db:
        users = seed_users(db)
        print(f"Demo accounts ready: {len(users)}")
        for folder in folders:
            if not folder.is_dir():
                print(f"No documents found in {folder}", file=sys.stderr)
                return 1
        try:
            ids = [i for folder in folders for i in seed_documents(db, users["admin"].id, folder)]
        except queue.QueueUnavailable:
            print("The document worker could not be reached. Check: docker compose ps")
            return 1
        print(f"Preparing {len(ids)} documents. The first run can take a few minutes...")
        if not approve_when_indexed(db, users["admin"].id, ids, timeout=900):
            print("Some documents are not ready. Check: docker compose logs worker")
            return 1
    print("Done. Sign-in details are in the README.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
