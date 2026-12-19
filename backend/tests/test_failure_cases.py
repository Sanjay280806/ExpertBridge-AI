"""Slice 6.11: the failure cases of spec §16, in one place.

Each case also has detailed tests elsewhere, listed in docs/security-review.md. These check the
promise to the person: a clear message, nothing lost, and no internal detail shown.
"""

from types import SimpleNamespace

import pytest

from app.core import client_ip as client_ip_module
from app.core.client_ip import client_ip
from app.services import registry
from app.services.ai.provider import AIUnavailable
from app.services.rag.embeddings import EmbeddingError
from tests.conftest import MemoryVectorStore, WordEmbeddings, ask

QUESTION = "How do I undo the last commit and keep the changes?"


class TimesOut:
    name, model, mode = "local", "test", "live"

    def generate(self, system, user, json_schema=None):
        raise AIUnavailable("The AI assistant took too long to answer.", diagnostic="ReadTimeout")

    def is_reachable(self) -> bool:
        return True


class NoEmbeddings(WordEmbeddings):
    def embed_query(self, value: str) -> list[float]:
        raise EmbeddingError("model file missing at /srv/models")


class SearchDown(MemoryVectorStore):
    def search(self, *_args):
        from app.services.rag.vector_store import VectorStoreError

        raise VectorStoreError("connection refused to chroma:8000")


@pytest.mark.parametrize(
    ("override", "hidden"),
    [
        ({"llm": TimesOut()}, "ReadTimeout"),
        ({"embeddings": NoEmbeddings()}, "/srv/models"),
        ({"vector_store": SearchDown()}, "chroma:8000"),
    ],
    ids=["ai-timeout", "embedding-failure", "vector-store-down"],
)
def test_an_ai_failure_keeps_the_question_and_explains_itself(
    add_document, sign_in, override, hidden
):
    add_document()
    junior = sign_in("junior1")
    with registry.override(**override):
        asked = ask(junior, QUESTION)
    reply = asked["reply"]
    assert reply["sender_type"] == "system"
    assert reply["kind"] == "ai_unavailable"
    assert hidden not in str(asked)
    # Nothing is lost: the question is saved and can become a ticket.
    messages = junior.get(f"/api/v1/conversations/{asked['conversation_id']}/messages").json()
    assert QUESTION in [m["content"] for m in messages["items"]]


def test_an_unreadable_upload_is_explained(sign_in):
    response = sign_in("admin").post(
        "/api/v1/knowledge/sources", files={"file": ("broken.pdf", b"%PDF-1.4 not really")}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "FILE_UNREADABLE"


def test_a_disallowed_file_type_is_refused(sign_in):
    response = sign_in("admin").post(
        "/api/v1/knowledge/sources", files={"file": ("tool.exe", b"MZ\x90\x00")}
    )
    assert response.status_code in (415, 422)


def test_a_duplicate_upload_names_the_earlier_document(add_document, sign_in):
    add_document()
    from tests.conftest import GIT_GUIDE

    again = sign_in("admin").post(
        "/api/v1/knowledge/sources", files={"file": ("copy.md", GIT_GUIDE)}
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "DUPLICATE_DOCUMENT"


def test_permission_denied_and_an_expired_session_are_clear(sign_in):
    from fastapi.testclient import TestClient

    from app.main import app

    refused = sign_in("junior1").get("/api/v1/admin/users")
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "PERMISSION_DENIED"
    with TestClient(app) as stranger:
        gone = stranger.get("/api/v1/users/me")
    assert gone.status_code == 401
    assert gone.json()["error"]["code"] == "NOT_AUTHENTICATED"


# --- The address behind a proxy (sign-in limit, slice 6.11) --------------------------------------


def _request(peer: str, forwarded: str | None = None):
    headers = {"x-forwarded-for": forwarded} if forwarded else {}
    return SimpleNamespace(client=SimpleNamespace(host=peer), headers=headers)


@pytest.fixture
def trusted(monkeypatch):
    def _set(spec: str) -> None:
        monkeypatch.setattr(
            client_ip_module, "get_settings", lambda: SimpleNamespace(trusted_proxies=spec)
        )

    return _set


def test_without_trusted_proxies_the_peer_is_the_client(trusted):
    trusted("")
    assert client_ip(_request("10.0.0.5", "203.0.113.7")) == "10.0.0.5"


def test_a_trusted_proxy_names_the_client(trusted):
    trusted("172.16.0.0/12")
    assert client_ip(_request("172.18.0.4", "203.0.113.7")) == "203.0.113.7"
    # Two proxies (Caddy, then the website): the first untrusted address from the right.
    assert client_ip(_request("172.18.0.4", "203.0.113.7, 172.18.0.9")) == "203.0.113.7"


def test_a_client_cannot_choose_its_own_address(trusted):
    trusted("172.16.0.0/12")
    # The client wrote 1.2.3.4; the proxy appended the real address.
    assert client_ip(_request("172.18.0.4", "1.2.3.4, 198.51.100.2")) == "198.51.100.2"
    # An untrusted peer's header is ignored.
    assert client_ip(_request("198.51.100.9", "1.2.3.4")) == "198.51.100.9"
