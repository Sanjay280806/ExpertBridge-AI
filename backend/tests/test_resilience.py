"""Slice 2.10: staying signed in, limits on questions, and working while the AI is down."""

import uuid
from datetime import timedelta

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.security import (
    CSRF_HEADER,
    REFRESH_COOKIE,
    SESSION_COOKIE,
    create_session_token,
)
from app.main import app
from app.models import AuditLog, Message, UserSession, utcnow
from app.services import registry
from app.services.ai.outage import outage
from app.services.ai.provider import AIUnavailable

API = "/api/v1"
REFRESH = f"{API}/auth/refresh"
ME = f"{API}/users/me"


def _refresh_cookie(client: TestClient) -> str:
    return next(c.value for c in client.cookies.jar if c.name == REFRESH_COOKIE)


def _expire_login_token(client: TestClient) -> None:
    """Replace the login cookie with one whose time is over, as after a long pause."""
    cookie = next(c for c in client.cookies.jar if c.name == SESSION_COOKIE)
    claims = jwt.decode(cookie.value, options={"verify_signature": False})
    expired = create_session_token(uuid.UUID(claims["sid"]), utcnow() - timedelta(seconds=1))
    client.cookies.set(SESSION_COOKIE, expired, domain=cookie.domain, path="/")


# --- Staying signed in -------------------------------------------------------------------------


def test_the_refresh_cookie_is_hidden_and_only_sent_to_the_refresh_address():
    with TestClient(app) as client:
        response = client.post(
            f"{API}/auth/login",
            json={"email": "junior1@demo.expertbridge.example", "password": "ExpertBridge-demo-1"},
        )
    cookie = next(
        c for c in response.headers.get_list("set-cookie") if c.startswith(f"{REFRESH_COOKIE}=")
    )
    assert "Path=/api/v1/auth/refresh" in cookie
    assert "HttpOnly" in cookie


def test_an_active_user_stays_signed_in_after_the_login_token_expires(sign_in):
    client = sign_in("junior1")
    _expire_login_token(client)
    assert client.get(ME).status_code == 401
    first = _refresh_cookie(client)

    refreshed = client.post(REFRESH)
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["email"].startswith("junior1@")
    assert _refresh_cookie(client) != first  # rotated
    assert client.get(ME).status_code == 200


def test_a_second_tab_may_use_the_replaced_token_for_a_moment(sign_in):
    client = sign_in("junior1")
    old = _refresh_cookie(client)
    assert client.post(REFRESH).status_code == 200
    with TestClient(app, raise_server_exceptions=False) as tab:
        tab.cookies.set(REFRESH_COOKIE, old, path="/api/v1/auth/refresh")
        tab.headers[CSRF_HEADER] = client.headers[CSRF_HEADER]
        response = tab.post(REFRESH)
        assert response.status_code == 200
        # The browser already has the newest refresh token, so none is sent again.
        assert REFRESH_COOKIE not in response.headers.get("set-cookie", "")


def test_a_replaced_token_used_later_ends_the_session(sign_in, db):
    client = sign_in("junior1")
    old = _refresh_cookie(client)
    assert client.post(REFRESH).status_code == 200
    db.execute(update(UserSession).values(refreshed_at=utcnow() - timedelta(minutes=5)))
    db.commit()
    with TestClient(app, raise_server_exceptions=False) as thief:
        thief.cookies.set(REFRESH_COOKIE, old, path="/api/v1/auth/refresh")
        thief.headers[CSRF_HEADER] = client.headers[CSRF_HEADER]
        assert thief.post(REFRESH).status_code == 401
    # Whoever had the token, the session has ended for everyone.
    assert client.get(ME).status_code == 401
    assert client.post(REFRESH).status_code == 401
    assert db.scalar(select(AuditLog).where(AuditLog.action == "auth.refresh_reused"))


def test_refreshing_needs_the_security_token_and_a_live_session(sign_in, db):
    client = sign_in("junior1")
    csrf = client.headers.pop(CSRF_HEADER)
    refused = client.post(REFRESH)
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "CSRF_FAILED"
    client.headers[CSRF_HEADER] = csrf

    assert client.post(f"{API}/auth/logout").status_code == 204
    ended = client.post(REFRESH)
    assert ended.status_code == 401
    assert ended.json()["error"]["code"] == "NOT_AUTHENTICATED"

    with TestClient(app) as stranger:
        assert stranger.post(REFRESH).status_code == 401


def test_a_session_without_activity_ends(sign_in, db):
    client = sign_in("junior1")
    db.execute(update(UserSession).values(expires_at=utcnow() - timedelta(seconds=1)))
    db.commit()
    assert client.post(REFRESH).status_code == 401


def test_activity_never_keeps_a_session_open_beyond_its_maximum(sign_in, db):
    client = sign_in("junior1")
    hours = get_settings().session_max_hours
    db.execute(update(UserSession).values(created_at=utcnow() - timedelta(hours=hours, minutes=-1)))
    db.commit()
    assert client.post(REFRESH).status_code == 200
    session = db.scalar(select(UserSession))
    db.refresh(session)
    assert session.expires_at <= session.created_at + timedelta(hours=hours)


def test_a_deactivated_account_cannot_refresh(sign_in, db, users):
    client = sign_in("junior1")
    users["junior1"].is_active = False
    db.merge(users["junior1"])
    db.commit()
    assert client.post(REFRESH).status_code == 401


# --- Limits on questions -----------------------------------------------------------------------


def _conversation(client) -> str:
    return client.post(f"{API}/conversations").json()["id"]


def _count_messages(db) -> int:
    return len(list(db.scalars(select(Message))))


def test_a_question_above_the_limit_is_refused_and_not_saved(sign_in, db, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_question_chars", 300)
    client = sign_in("junior1")
    conversation = _conversation(client)
    for path in ("messages", "messages/stream"):
        response = client.post(
            f"{API}/conversations/{conversation}/{path}", json={"content": "x" * 301}
        )
        assert response.status_code == 422
        error = response.json()["error"]
        assert error["code"] == "QUESTION_TOO_LONG"
        assert "300 characters" in error["message"]
    assert _count_messages(db) == 0
    assert client.get(f"{API}/ai/status").json()["max_question_chars"] == 300


def test_too_many_questions_are_refused_before_saving(sign_in, db, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_chat_per_minute", 2)
    client = sign_in("junior1")
    conversation = _conversation(client)
    url = f"{API}/conversations/{conversation}/messages"
    for number in range(2):
        assert client.post(url, json={"content": f"Question {number}?"}).status_code == 201
    saved = _count_messages(db)
    refused = client.post(url, json={"content": "One more?"})
    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "RATE_LIMITED"
    assert refused.headers["Retry-After"] == "60"
    assert "still in the box" in refused.json()["error"]["message"]
    assert _count_messages(db) == saved
    # The limit is per person.
    other = sign_in("junior2")
    other_url = f"{API}/conversations/{_conversation(other)}/messages"
    assert other.post(other_url, json={"content": "Hello?"}).status_code == 201


# --- When the AI model is down -----------------------------------------------------------------


class Unreachable:
    name, model, mode = "local", "test", "live"

    def __init__(self) -> None:
        self.calls = 0

    def generate(self, system, user, json_schema=None):
        self.calls += 1
        raise AIUnavailable(
            "The AI assistant is not available right now.", diagnostic="ConnectError"
        )

    def is_reachable(self) -> bool:
        return False


def test_during_an_outage_questions_are_kept_and_answered_at_once(add_document, sign_in):
    add_document()
    client = sign_in("junior1")
    conversation = _conversation(client)
    url = f"{API}/conversations/{conversation}/messages"
    model = Unreachable()
    with registry.override(llm=model):
        first = client.post(url, json={"content": "How do I undo a commit?"}).json()
        second = client.post(url, json={"content": "How do I name a branch?"}).json()
    for reply in (first["reply"], second["reply"]):
        assert reply["sender_type"] == "system"
        assert reply["kind"] == "ai_unavailable"
        assert reply["sources"] == []
        assert "Ask a senior employee" in reply["content"]
    # The second question did not wait for the server again.
    assert model.calls == 1
    # The questions are saved, so a ticket can be raised from them.
    ticket = client.post(
        f"{API}/tickets",
        json={
            "title": "AI is down",
            "description": "Please help",
            "message_id": second["question"]["id"],
        },
    )
    assert ticket.status_code == 201
    shared = ticket.json()["shared_context"]["messages"]
    assert [m["content"] for m in shared] == ["How do I name a branch?"]


def test_the_pause_ends_and_the_model_is_asked_again(add_document, sign_in, monkeypatch):
    add_document()
    client = sign_in("junior1")
    url = f"{API}/conversations/{_conversation(client)}/messages"
    model = Unreachable()
    with registry.override(llm=model):
        client.post(url, json={"content": "First?"})
    outage.worked()  # as when the pause is over
    reply = client.post(url, json={"content": "How do I undo the last commit?"}).json()["reply"]
    assert reply["sender_type"] == "assistant"


def test_a_single_slow_answer_does_not_pause_the_assistant(add_document, sign_in):
    add_document()
    client = sign_in("junior1")
    url = f"{API}/conversations/{_conversation(client)}/messages"

    class Slow(Unreachable):
        def generate(self, system, user, json_schema=None):
            self.calls += 1
            raise AIUnavailable(
                "The AI assistant took too long to answer.", diagnostic="ReadTimeout"
            )

    model = Slow()
    with registry.override(llm=model):
        client.post(url, json={"content": "First?"})
        client.post(url, json={"content": "Second?"})
    assert model.calls == 2
