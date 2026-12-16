"""Requests from outside must not be able to block the system or reveal private text."""

import asyncio
import json
import logging
import sys
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app import seed
from app.core.body_limit import BodyLimitMiddleware
from app.core.config import get_settings
from app.core.logging import JsonFormatter, redact
from app.main import app, create_app
from app.models import Message
from app.services import conversations
from app.services.ingestion.chunking import chunk_document

UPLOAD = "/api/v1/knowledge/sources"
LOGIN = "/api/v1/auth/login"


@pytest.mark.parametrize("value", ["a-" * 25_000, "a" * 50_000, "eyJ-" * 12_000, 'token="' * 7_000])
def test_long_text_is_logged_quickly(value):
    started = time.perf_counter()
    redact(value)
    assert time.perf_counter() - started < 0.5


def test_a_shortened_log_text_keeps_its_end_and_hides_secrets():
    logged = redact("x" * 50_000 + " password=TOPSECRET the real reason")
    assert len(logged) < 11_000
    assert logged.endswith("the real reason")
    assert "TOPSECRET" not in logged


@pytest.mark.parametrize("line", ["# a" + " " * 50_000 + "b", "# " + "# " * 25_000, "`" * 50_000])
def test_a_strange_document_is_split_quickly(line):
    started = time.perf_counter()
    chunk_document(line.encode(), "text/markdown", 800, 120)
    assert time.perf_counter() - started < 1


def test_a_database_error_does_not_log_private_text(sign_in, monkeypatch, caplog):
    junior = sign_in("junior1")
    conversation = junior.post("/api/v1/conversations").json()["id"]

    def refused_by_postgres(**values):
        return Message(**values | {"content": values["content"] + "\x00"})

    monkeypatch.setattr(conversations, "Message", refused_by_postgres)
    response = junior.post(
        f"/api/v1/conversations/{conversation}/messages", json={"content": "PRIVATE-QUESTION"}
    )
    assert response.status_code == 500
    logged = "\n".join(JsonFormatter().format(record) for record in caplog.records)
    assert "Unexpected error" in logged
    assert "PRIVATE-QUESTION" not in logged


def test_values_repeated_by_the_database_are_not_logged(db):
    private = "first line\nPRIVATE-" + "TEXT"  # In two parts, because the log shows this code.
    try:
        db.execute(text("CREATE TEMP TABLE probe (body text, size int CHECK (size > 0))"))
        db.execute(text("INSERT INTO probe VALUES (:body, 0)"), {"body": private})
    except IntegrityError:
        record = logging.LogRecord("app", logging.ERROR, __file__, 1, "x", None, sys.exc_info())
    logged = json.loads(JsonFormatter().format(record))["exception"]
    assert "PRIVATE-TEXT" not in logged
    assert "DETAIL: [redacted]" in logged
    assert "INSERT INTO probe" in logged
    db.rollback()


def test_characters_that_cannot_be_stored_are_removed(sign_in):
    junior = sign_in("junior1")
    conversation = junior.post("/api/v1/conversations").json()["id"]
    answer = junior.post(
        f"/api/v1/conversations/{conversation}/messages", json={"content": "copied\x00 text"}
    )
    assert answer.json()["question"]["content"] == "copied text"
    source = sign_in("admin").post(
        UPLOAD, files={"file": ("a.txt", b"text")}, data={"title": "My\x00 title"}
    )
    assert source.json()["title"] == "My title"


def test_a_huge_page_number_is_refused(sign_in):
    response = sign_in("junior1").get("/api/v1/conversations?offset=99999999999999999999")
    assert response.status_code == 422


# --- Size of a request -------------------------------------------------------------------------


def test_a_large_request_is_refused_before_signing_in():
    with TestClient(app) as client:
        too_long = client.post(LOGIN, content=b"x" * (2 * 1024 * 1024))
        too_big = client.post(UPLOAD, files={"file": ("a.txt", b"x" * (3 * 1024 * 1024))})
    assert (too_long.status_code, too_long.json()["error"]["code"]) == (413, "REQUEST_TOO_LARGE")
    assert (too_big.status_code, too_big.json()["error"]["code"]) == (413, "FILE_TOO_LARGE")
    assert "1 MB" in too_big.json()["error"]["message"]


@pytest.mark.parametrize(("megabytes", "left_unread"), [(20, 0), (30, 30)])
def test_a_large_file_is_read_to_its_end_before_the_refusal(megabytes, left_unread):
    """Otherwise the website, which is still sending, shows an error of its own instead."""
    parts = [b"x" * 1024 * 1024] * megabytes
    unread_at_answer = []

    async def receive():
        parts.pop()
        return {"type": "http.request", "body": b"", "more_body": bool(parts)}

    async def send(message):
        if message["type"] == "http.response.start":
            unread_at_answer.append((message["status"], len(parts)))

    length = str(megabytes * 1024 * 1024).encode()
    scope = {"type": "http", "path": UPLOAD, "headers": [(b"content-length", length)]}
    asyncio.run(BodyLimitMiddleware(app, 5 * 1024 * 1024)(scope, receive, send))
    assert unread_at_answer == [(413, left_unread)]


def test_a_large_request_without_a_declared_size_is_refused():
    def parts():
        for _ in range(3):
            yield b"x" * (1024 * 1024)

    with TestClient(app) as client:
        response = client.post(LOGIN, content=parts(), headers={"Content-Type": "application/json"})
    assert response.status_code == 413


def test_a_file_just_under_the_limit_is_accepted(sign_in):
    content = b"word " * (1024 * 1024 // 5)
    response = sign_in("admin").post(UPLOAD, files={"file": ("big.txt", content)})
    assert response.status_code == 201


# --- Production mode ---------------------------------------------------------------------------


@pytest.fixture
def production(monkeypatch):
    monkeypatch.setattr(get_settings(), "app_env", "production")


def test_demo_accounts_do_not_work_in_production(sign_in, production):
    with TestClient(app) as client:
        body = {"email": f"admin@{seed.DEMO_DOMAIN}", "password": seed.DEMO_PASSWORD}
        assert client.post(LOGIN, json=body).status_code == 401


def test_an_open_demo_session_ends_in_production(sign_in, monkeypatch):
    admin = sign_in("admin")
    monkeypatch.setattr(get_settings(), "app_env", "production")
    assert admin.get("/api/v1/users/me").status_code == 401


def test_production_hides_development_tools(production, monkeypatch, db, users):
    users["admin"].email = "admin@company.example"
    db.merge(users["admin"])
    db.commit()
    with TestClient(create_app(), base_url="https://testserver") as client:
        body = {"email": "admin@company.example", "password": seed.DEMO_PASSWORD}
        signed_in = client.post(LOGIN, json=body)
        assert signed_in.status_code == 200
        assert all("Secure" in c for c in signed_in.headers.get_list("set-cookie"))
        client.headers["X-CSRF-Token"] = client.cookies["eb_csrf"]
        assert client.post("/api/v1/dev/ai-test").status_code == 404
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/api/v1/health/ready").json()["components"] is None


def test_demo_data_is_refused_in_production(production, capsys):
    assert seed.main() == 1
    assert "not allowed in production" in capsys.readouterr().err


def test_other_websites_cannot_read_answers():
    with TestClient(app) as client:
        own = client.get("/api/v1/health", headers={"Origin": "http://localhost:3000"})
        other = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert own.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-origin" not in other.headers


def test_access_log_shortens_long_addresses(caplog):
    caplog.set_level(logging.INFO, "app.access")
    with TestClient(app) as client:
        client.get("/api/v1/" + "a-" * 2_000)
    (record,) = [r for r in caplog.records if r.name == "app.access"]
    assert len(json.loads(JsonFormatter().format(record))["path"]) == 300
