"""Adds fictional demo accounts, documents and articles. Safe to run again. Refused in production.

Run with: docker compose exec backend python -m app.seed
Also the knowledge base: docker compose exec backend python -m app.seed --knowledge-base
"""

import argparse
import sys
import time
import uuid
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import DEMO_DOMAIN, get_settings
from app.core.db import session_scope
from app.core.permissions import ROLE_DESCRIPTIONS, RoleName, permissions_for
from app.core.security import hash_password
from app.demo_articles import DEMO_ARTICLES, DEMO_TAG, DemoArticle
from app.models import (
    Category,
    Department,
    KnowledgeArticle,
    KnowledgeArticleVersion,
    KnowledgeSource,
    LearningAssignment,
    LearningModule,
    MentorAssignment,
    MentorProfile,
    Notification,
    Role,
    Team,
    User,
    UserRole,
    utcnow,
)
from app.models.knowledge import DEFAULT_CATEGORIES
from app.schemas import AccessIn, ArticleIn
from app.seed_learning import seed_learning, seed_paths
from app.services import articles, audit, knowledge
from app.services.auth import CurrentUser
from app.services.files import check_upload
from app.workers import queue

DEMO_PASSWORD = "ExpertBridge-demo-1"  # noqa: S105 - local demo only, documented in the README
DEMO_DOCUMENT_NOTE = "Fictional demo document"
SAMPLE_DOCUMENTS = Path("/srv/data/sample_documents")
# Optional, larger set of fictional documents. Not loaded by default, because it covers topics
# that the presentation (guide.md) and the browser tests use as "not enough evidence" questions.
KNOWLEDGE_BASE = Path("/srv/data/knowledge_base")
# Loaded by default. Each is shared only with the team named in TEAM_ACCESS.
TEAM_DOCUMENTS = Path("/srv/data/team_documents")
TEAM_ACCESS = {"payments-dispute-handling.md": "Payments"}

# Two demo teams, so that team access can be shown: junior1 sees the Payments documents, and
# junior2 does not. junior3 has no team, and sees only documents for the whole organisation.
DEMO_DEPARTMENT = "Engineering"
DEMO_TEAMS = ("Payments", "Mobile apps")
DEMO_MEMBERS = {
    "junior1": "Payments",
    "mentor1": "Payments",
    "junior2": "Mobile apps",
    "mentor2": "Mobile apps",
    "junior4": "Payments",
}

SAMPLE_CATEGORIES = {
    "api-troubleshooting.md": "APIs and integrations",
    "ci-error-codes.md": "CI/CD and deployment concepts",
    "code-review-guidelines.md": "Coding standards and code review",
    "database-connection-guide.md": "Databases and SQL",
    "debugging-checklist.md": "Testing and debugging",
    "deployment-policy.md": "CI/CD and deployment concepts",
    "git-workflow.md": "Git and version control",
    "payments-dispute-handling.md": "Internal tools and engineering processes",
    "release-team-handbook.md": "CI/CD and deployment concepts",
    "vpn-setup-guide.md": "Development environment setup",
}

# (email name, full name, job title, experience level, role)
DEMO_USERS = [
    ("admin", "Priya Raman", "Platform Administrator", "Senior", RoleName.ADMIN),
    ("reviewer", "Daniel Okafor", "Engineering Team Lead", "Lead", RoleName.REVIEWER),
    ("mentor1", "Meera Iyer", "Senior Backend Engineer", "Senior", RoleName.MENTOR),
    ("mentor2", "Tomas Silva", "Senior Frontend Engineer", "Senior", RoleName.MENTOR),
    ("junior1", "Arun Kumar", "Graduate Developer", "New graduate", RoleName.JUNIOR),
    ("junior2", "Lena Fischer", "Junior Developer", "One year", RoleName.JUNIOR),
    ("junior3", "Sam Carter", "Developer Intern", "Intern", RoleName.JUNIOR),
    ("junior4", "Nora Patel", "Graduate Developer", "New graduate", RoleName.JUNIOR),
]
# Signs in for the first time in the demo, so sees the welcome page once (slice 5.3). The other
# accounts are made as already onboarded.
NEW_JOINERS = {"junior4"}
# Each junior's own mentor, shown at onboarding. junior3 has none, to show that case.
DEMO_MENTORS = {"junior1": "mentor1", "junior2": "mentor2", "junior4": "mentor1"}
# A mentor's recommendation for their junior (slice 5.6): (junior, mentor, module, note).
DEMO_LEARNING_ASSIGNMENTS = [
    (
        "junior1",
        "mentor1",
        "SQL fundamentals",
        "Our services read from PostgreSQL a lot. This will help with the reporting tasks.",
    ),
]


def seed_roles(db: Session) -> dict[str, Role]:
    roles = {role.name: role for role in db.scalars(select(Role))}
    for name, description in ROLE_DESCRIPTIONS.items():
        if name not in roles:
            roles[name] = Role(name=name, description=description)
            db.add(roles[name])
    db.flush()
    return roles


def seed_categories(db: Session) -> None:
    """Migration 0006 adds them. This puts back any that are missing, for example in tests."""
    existing = set(db.scalars(select(Category.name)))
    db.add_all(Category(name=name) for name in DEFAULT_CATEGORIES if name not in existing)
    db.commit()


def seed_teams(db: Session) -> dict[str, Team]:
    department = db.scalar(select(Department).where(Department.name == DEMO_DEPARTMENT))
    if department is None:
        department = Department(name=DEMO_DEPARTMENT, description="Fictional demo department")
        db.add(department)
        db.flush()
    teams = {
        team.name: team
        for team in db.scalars(select(Team).where(Team.department_id == department.id))
    }
    for name in DEMO_TEAMS:
        if name not in teams:
            teams[name] = Team(department_id=department.id, name=name)
            db.add(teams[name])
    db.flush()
    return teams


# Two mentors with different expertise (spec §16: demo data), so that choosing and routing differ.
MENTOR_PROFILES = {
    "mentor1": (
        "Backend and database work: SQL, migrations, APIs and the services behind them.",
        ["Databases and SQL", "Backend development", "APIs and integrations", "PostgreSQL"],
    ),
    "mentor2": (
        "Frontend and delivery: React, the release pipeline and Git workflows.",
        [
            "Frontend development",
            "Git and version control",
            "CI/CD and deployment concepts",
            "React",
        ],
    ),
}


def seed_mentor_profiles(db: Session, users: dict[str, User]) -> None:
    """Only creates missing profiles, so a profile changed by hand is kept."""
    for key, (bio, expertise) in MENTOR_PROFILES.items():
        user = users.get(key)
        if user is not None and db.get(MentorProfile, user.id) is None:
            db.add(MentorProfile(user_id=user.id, bio=bio, expertise_tags=expertise))


def seed_users(db: Session) -> dict[str, User]:
    roles = seed_roles(db)
    teams = seed_teams(db)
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
                onboarding_completed=key not in NEW_JOINERS,
            )
            db.add(user)
            db.flush()
            admin_id = admin_id or user.id
            db.add(UserRole(user_id=user.id, role_id=roles[role].id, assigned_by=admin_id))
            audit.record(db, "user.seeded", "user", user.id, None, role=role)
        admin_id = admin_id or user.id
        # Only sets a missing team, so a team changed by hand is kept.
        if user.team_id is None and key in DEMO_MEMBERS:
            team = teams[DEMO_MEMBERS[key]]
            user.team_id, user.department_id = team.id, team.department_id
        users[key] = user
    db.flush()
    seed_mentor_profiles(db, users)
    seed_mentor_assignments(db, users)
    db.commit()
    return users


def seed_mentor_assignments(db: Session, users: dict[str, User]) -> None:
    """Only for a junior without an active mentor, so a change made by hand is kept."""
    taken = set(db.scalars(select(MentorAssignment.junior_user_id).where(MentorAssignment.active)))
    for junior, mentor in DEMO_MENTORS.items():
        if users[junior].id not in taken:
            db.add(
                MentorAssignment(
                    junior_user_id=users[junior].id,
                    mentor_user_id=users[mentor].id,
                    assigned_by_user_id=users["admin"].id,
                )
            )
    db.flush()


def seed_learning_assignments(db: Session, users: dict[str, User]) -> None:
    """Only once: a recommendation withdrawn by hand is not made again."""
    modules = {item.title: item.id for item in db.scalars(select(LearningModule))}
    for junior, mentor, title, note in DEMO_LEARNING_ASSIGNMENTS:
        done = db.scalar(
            select(LearningAssignment.id).where(
                LearningAssignment.user_id == users[junior].id,
                LearningAssignment.module_id == modules[title],
            )
        )
        if done is None:
            db.add(
                LearningAssignment(
                    user_id=users[junior].id,
                    module_id=modules[title],
                    assigned_by_user_id=users[mentor].id,
                    kind="recommended",
                    note=note,
                )
            )
    db.commit()


def seed_documents(db: Session, owner_id: uuid.UUID, folder: Path) -> list[uuid.UUID]:
    """Uses the same upload and ingestion steps as a real document."""
    settings = get_settings()
    categories = {item.name: item.id for item in db.scalars(select(Category))}
    teams = {item.name: item.id for item in db.scalars(select(Team))}
    ids = []
    for path in sorted(folder.glob("*.md")):
        category_id = categories.get(SAMPLE_CATEGORIES.get(path.name, ""))
        existing = db.scalar(
            select(KnowledgeSource).where(
                KnowledgeSource.file_name == path.name,
                KnowledgeSource.description == DEMO_DOCUMENT_NOTE,
            )
        )
        if existing is None:
            with path.open("rb") as stream:
                file = check_upload(path.name, stream, ["md"], settings.max_upload_bytes)
            title = file.data.decode("utf-8").splitlines()[0].lstrip("# ").strip()
            team = TEAM_ACCESS.get(path.name)
            existing = knowledge.add_source(
                db,
                owner_id,
                file,
                title,
                DEMO_DOCUMENT_NOTE,
                category_id=category_id,
                access_scope="team" if team else "organisation",
                team_ids=[teams[team]] if team else [],
            )
        elif existing.status == "archived":
            continue  # an administrator took it out of use
        else:
            if existing.category_id is None and category_id is not None:
                existing.category_id = category_id
                db.commit()
            if existing.status == "indexed":
                ids.append(existing.id)
                continue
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
                # A document that a person rejected stays rejected.
                if source.approval_status == "pending":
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


def _signed_in(users: dict[str, User], key: str) -> CurrentUser:
    roles = [role for name, *_, role in DEMO_USERS if name == key]
    return CurrentUser(users[key], uuid.uuid4(), roles, permissions_for(roles))


def seed_articles(db: Session, users: dict[str, User]) -> int:
    """Uses the same steps as a real article. Returns how many were added."""
    # The first title of an approved article stays in its versions, also after it was changed.
    known = set(db.scalars(select(KnowledgeArticle.title)))
    known |= set(db.scalars(select(KnowledgeArticleVersion.title)))
    added = [_add_article(db, users, demo) for demo in DEMO_ARTICLES if demo.title not in known]
    # Nothing to do for the people who were told about articles that are approved already.
    decided = [article.id for article in added if article.status == "approved"]
    db.execute(
        update(Notification).where(Notification.target_id.in_(decided)).values(read_at=utcnow())
    )
    db.commit()
    return len(added)


def _add_article(db: Session, users: dict[str, User], demo: DemoArticle) -> KnowledgeArticle:
    writer, reviewer = _signed_in(users, demo.author), _signed_in(users, "reviewer")
    teams = db.scalars(select(Team.id).where(Team.name == demo.team)).all() if demo.team else []
    form = ArticleIn(
        title=demo.title,
        summary=demo.summary,
        body_markdown=demo.body,
        category_id=db.scalar(select(Category.id).where(Category.name == demo.category)),
        tags=[*demo.tags, DEMO_TAG],
        owner_user_id=None,
        related_source_ids=[],
        access=AccessIn(scope="team" if demo.team else "organisation", team_ids=list(teams)),
        source_ticket_id=None,
    )
    article = articles.create(db, writer, form)
    if demo.status != "draft":
        article = articles.submit(db, writer, article.id, article.updated_at)
    if demo.status == "approved":
        seen = article.updated_at
        article = articles.review(db, reviewer, article.id, "approved", None, seen)
    return article


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Adds fictional demo data.")
    parser.add_argument(
        "--knowledge-base",
        action="store_true",
        help=f"also add the documents in {KNOWLEDGE_BASE}",
    )
    args = parser.parse_args(argv or [])
    if get_settings().is_production:
        print("Demo data is not allowed in production.", file=sys.stderr)
        return 1
    folders = [SAMPLE_DOCUMENTS, TEAM_DOCUMENTS]
    if args.knowledge_base:
        folders.append(KNOWLEDGE_BASE)
    with session_scope() as db:
        users = seed_users(db)
        seed_categories(db)
        seed_learning(db)
        seed_paths(db)
        seed_learning_assignments(db, users)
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
        print(f"Demo articles added: {seed_articles(db, users)}")
    print("Done. Sign-in details are in the README.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
