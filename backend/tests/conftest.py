"""Test setup: a real PostgreSQL database, a simulated model and an in-memory search index."""

import hashlib
import math
import os
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

_BASE_URL = make_url(
    os.environ.get("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5433/postgres")
)
_TEST_URL = _BASE_URL.set(database="expertbridge_test")

# Set before the application is imported, so that tests never touch development data.
os.environ.update(
    APP_ENV="test",
    DATABASE_URL=_TEST_URL.render_as_string(hide_password=False),
    REDIS_URL="redis://127.0.0.1:1/0",  # unreachable on purpose: limits use the local fallback
    SECRET_KEY="test-secret-that-is-long-enough-for-checks",
    FRONTEND_URL="http://localhost:3000",
    LLM_PROVIDER="fake",
    AI_MIN_RELEVANCE="0.2",
    ALLOWED_UPLOAD_TYPES="pdf,docx,txt,md",
    MAX_UPLOAD_SIZE_MB="1",
    RATE_LIMIT_LOGIN_PER_MINUTE="5",
    UPLOAD_DIRECTORY=tempfile.mkdtemp(prefix="expertbridge-tests-"),
)

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import seed  # noqa: E402
from app.core import rate_limit  # noqa: E402
from app.core.db import get_engine, session_scope  # noqa: E402
from app.core.security import CSRF_COOKIE, CSRF_HEADER  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, User  # noqa: E402
from app.services import registry  # noqa: E402
from app.services.ai.fake_provider import FakeProvider, meaningful_words  # noqa: E402
from app.services.ai.outage import outage  # noqa: E402
from app.services.ingestion.articles import index_article  # noqa: E402
from app.services.ingestion.service import ingest_source  # noqa: E402
from app.services.rag.vector_store import VectorHit, VectorRecord  # noqa: E402
from app.workers import queue  # noqa: E402

_SIZE = 8192  # large enough that two different words hardly ever share a place


class WordEmbeddings:
    """Texts that share words get similar vectors. Enough to test the surrounding logic."""

    model = "test-words"

    def embed_query(self, value: str) -> list[float]:
        vector = [0.0] * _SIZE
        for word in meaningful_words(value):
            vector[int(hashlib.sha256(word.encode()).hexdigest(), 16) % _SIZE] += 1
        length = math.sqrt(sum(v * v for v in vector)) or 1
        return [v / length for v in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(value) for value in texts]


class MemoryVectorStore:
    def __init__(self) -> None:
        self.records: dict[str, VectorRecord] = {}

    def replace_source(self, source_id: str, records: list[VectorRecord]) -> None:
        self.records = {k: r for k, r in self.records.items() if r.source_id != source_id}
        self.records.update({r.id: r for r in records})

    def search(self, vector: list[float], top_k: int, source_ids: list[str]) -> list[VectorHit]:
        hits = [
            VectorHit(r.id, sum(a * b for a, b in zip(vector, r.vector, strict=True)))
            for r in self.records.values()
            if r.source_id in source_ids
        ]
        return sorted(hits, key=lambda hit: hit.score, reverse=True)[:top_k]

    def is_reachable(self) -> bool:
        return True


@pytest.fixture(scope="session", autouse=True)
def _database() -> Iterator[None]:
    """Create the test database with the real migrations, not from the models."""
    admin = create_engine(_BASE_URL.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text("DROP DATABASE IF EXISTS expertbridge_test WITH (FORCE)"))
        connection.execute(text("CREATE DATABASE expertbridge_test"))
    command.upgrade(Config(str(Path(__file__).parent.parent / "alembic.ini")), "head")
    yield
    get_engine().dispose()
    with admin.connect() as connection:
        connection.execute(text("DROP DATABASE IF EXISTS expertbridge_test WITH (FORCE)"))
    admin.dispose()


@pytest.fixture(scope="session")
def _password_hash() -> str:
    return seed.hash_password(seed.DEMO_PASSWORD)


@pytest.fixture(autouse=True)
def users(_database, _password_hash, monkeypatch) -> Iterator[dict[str, User]]:
    """Every test starts with empty tables and the eight demo accounts."""
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    with get_engine().begin() as connection:
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    rate_limit._local._counts.clear()
    outage.worked()
    # Argon2 is slow by design, so the same hash is reused for all test accounts.
    monkeypatch.setattr(seed, "hash_password", lambda _: _password_hash)
    with session_scope() as db:
        seed.seed_categories(db)
        yield seed.seed_users(db)


@pytest.fixture
def db() -> Iterator[Session]:
    with session_scope() as session:
        yield session


@pytest.fixture(autouse=True)
def adapters(monkeypatch) -> Iterator[MemoryVectorStore]:
    """Replace external services, and prepare documents and articles at once instead of in the
    worker."""
    store = MemoryVectorStore()

    def run_now(source_id) -> None:
        with session_scope() as session:
            ingest_source(session, source_id)

    def index_now(article_id) -> None:
        with session_scope() as session:
            index_article(session, article_id)

    monkeypatch.setattr(queue, "enqueue_ingestion", run_now)
    monkeypatch.setattr(queue, "enqueue_article", index_now)
    with registry.override(llm=FakeProvider(), embeddings=WordEmbeddings(), vector_store=store):
        yield store


SignIn = Callable[[str], TestClient]


@pytest.fixture
def sign_in() -> Iterator[SignIn]:
    clients: list[TestClient] = []

    def _sign_in(name: str) -> TestClient:
        client = TestClient(app, raise_server_exceptions=False)
        clients.append(client)
        response = client.post(
            "/api/v1/auth/login",
            json={"email": f"{name}@{seed.DEMO_DOMAIN}", "password": seed.DEMO_PASSWORD},
        )
        assert response.status_code == 200, response.text
        client.headers[CSRF_HEADER] = client.cookies[CSRF_COOKIE]
        return client

    yield _sign_in
    for client in clients:
        client.close()


GIT_GUIDE = b"""# Git Guide

## Branch names

Use the pattern fix/ticket-description when naming a branch for a bug.

## Undoing a commit

Run git reset --soft HEAD~1 to undo the last commit and keep the changes.
"""


@pytest.fixture
def add_document(sign_in) -> Callable[..., dict]:
    def _add(content: bytes = GIT_GUIDE, name: str = "git-guide.md", approve: bool = True) -> dict:
        admin = sign_in("admin")
        response = admin.post("/api/v1/knowledge/sources", files={"file": (name, content)})
        assert response.status_code == 201, response.text
        source = response.json()
        if approve:
            response = admin.post(f"/api/v1/knowledge/sources/{source['id']}/approve")
            assert response.status_code == 200, response.text
        return admin.get(f"/api/v1/knowledge/sources/{source['id']}").json()

    return _add


def ask(client: TestClient, question: str) -> dict:
    """Start a conversation, ask one question, and return the conversation ID and messages."""
    conversation = client.post("/api/v1/conversations").json()
    response = client.post(
        f"/api/v1/conversations/{conversation['id']}/messages", json={"content": question}
    )
    assert response.status_code == 201, response.text
    return {"conversation_id": conversation["id"], **response.json()}


def escalate(client: TestClient, message_id: str | None = None, **fields) -> dict:
    body = {"title": "Need help", "description": "Please help me", "message_id": message_id}
    response = client.post("/api/v1/tickets", json=body | fields)
    assert response.status_code == 201, response.text
    return response.json()
