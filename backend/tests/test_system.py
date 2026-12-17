import json
import logging

import pytest
import redis
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core import rate_limit
from app.core.config import PLACEHOLDER_SECRET, Settings
from app.core.errors import AppError
from app.core.logging import JsonFormatter, redact
from app.main import app
from app.services import dashboard, health
from app.services.files import LocalFileStorage

REQUIRED = {
    "database_url": "postgresql+psycopg://localhost/x",
    "redis_url": "redis://localhost",
    "secret_key": "s" * 40,
}


def _settings(**values) -> Settings:
    return Settings(**{**REQUIRED, "app_env": "development", "llm_provider": "local", **values})


# --- Settings ----------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["DATABASE_URL", "REDIS_URL", "SECRET_KEY"])
def test_missing_required_setting_stops_startup(monkeypatch, name):
    monkeypatch.delenv(name)
    with pytest.raises(ValidationError, match=name.lower()):
        Settings()


@pytest.mark.parametrize(
    ("written", "used"),
    [
        ("", ""),
        ("192.168.1.5:8000", "http://192.168.1.5:8000/v1"),
        ("localhost:8000/", "http://localhost:8000/v1"),
        (" http://model.test:8000/v1/ ", "http://model.test:8000/v1"),
        ("https://model.test/api/openai", "https://model.test/api/openai"),
    ],
)
def test_a_short_model_address_is_completed(written, used):
    assert _settings(local_llm_base_url=written).local_llm_base_url == used


def test_missing_ai_settings_do_not_stop_startup():
    assert _settings(local_llm_base_url="", local_llm_model="").llm_provider == "local"


@pytest.mark.parametrize(
    "values",
    [
        {"secret_key": "short"},
        {"app_env": "production", "llm_provider": "fake"},
        {"app_env": "production", "secret_key": PLACEHOLDER_SECRET},
        {"ai_chunk_size": 200, "ai_chunk_overlap": 200},
        {"local_llm_base_url": "ftp://192.168.1.5:8000"},
        {"local_llm_base_url": "http://host.docker.internal:PORT/v1"},
        {"llm_timeout_seconds": 600},
    ],
)
def test_unsafe_settings_are_refused(values):
    with pytest.raises(ValidationError):
        _settings(**values)


def test_unsupported_file_types_are_left_out():
    wanted = "pdf, csv, md ,TXT"
    assert _settings(allowed_upload_types=wanted).upload_types == ["pdf", "md", "txt"]


# --- Health ------------------------------------------------------------------------------------


@pytest.fixture
def components(monkeypatch):
    """Control the result of each check."""
    values = dict.fromkeys(("database", "redis", "vector_store", "worker", "ai_model"), "up")
    monkeypatch.setattr(health, "check_components", lambda: values)
    return values


def test_health_reports_each_part(components):
    with TestClient(app) as client:
        assert client.get("/api/v1/health").json()["status"] == "ok"
        assert client.get("/api/v1/health/ready").json()["status"] == "ok"
        components["worker"] = "down"
        degraded = client.get("/api/v1/health/ready")
        assert (degraded.status_code, degraded.json()["status"]) == (200, "degraded")
        components["database"] = "down"
        assert client.get("/api/v1/health/ready").status_code == 503


def test_missing_ai_settings_do_not_count_as_a_failure(components):
    components["ai_model"] = "not_configured"
    with TestClient(app) as client:
        assert client.get("/api/v1/health/ready").json()["status"] == "ok"


def test_real_checks_notice_that_redis_is_down(monkeypatch):
    monkeypatch.setattr(health, "_cache", None)
    monkeypatch.setattr(health.queue, "worker_is_running", lambda: False)
    result = health.check_components()
    assert result["database"] == "up"
    assert result["redis"] == "down"
    assert result["ai_model"] == "simulated"


def test_a_stopped_redis_is_not_tried_again_at_once(monkeypatch):
    tries = []

    class Stopped:
        def pipeline(self):
            tries.append(1)
            raise redis.ConnectionError

    monkeypatch.setattr(rate_limit, "_redis_paused_until", 0.0)
    monkeypatch.setattr(rate_limit, "get_redis", Stopped)
    for _ in range(3):
        rate_limit.check_rate_limit("test", "someone", 3)
    with pytest.raises(AppError):
        rate_limit.check_rate_limit("test", "someone", 3)
    assert len(tries) == 1


def test_admin_can_send_a_test_prompt(sign_in):
    result = sign_in("admin").post("/api/v1/dev/ai-test").json()
    assert result["provider"] == "fake"
    assert "simulated" in result["reply"]


# --- Errors and logs ---------------------------------------------------------------------------


def test_unexpected_error_shows_no_details(sign_in, monkeypatch):
    def broken(*_args):
        raise RuntimeError("secret detail")

    client = sign_in("junior1")
    monkeypatch.setattr(dashboard, "build", broken)
    response = client.get("/api/v1/dashboard", headers={"X-Request-ID": "request-12345"})
    assert response.status_code == 500
    assert response.headers["x-request-id"] == "request-12345"
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "secret detail" not in response.text


def test_unknown_address_uses_the_same_error_format():
    with TestClient(app) as client:
        response = client.get("/api/v1/nothing-here")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


@pytest.mark.parametrize(
    "text",
    [
        "Authorization: Bearer TOPSECRET",
        '{"password": "TOPSECRET"}',
        "api_key=TOPSECRET&x=1",
        "postgresql://user:TOPSECRET@db/name",
        "LOCAL_LLM_API_KEY=TOPSECRET",
    ],
)
def test_secrets_are_removed_from_logs(text):
    assert "TOPSECRET" not in redact(text)


def test_logs_are_json():
    record = logging.LogRecord("x", logging.INFO, "f", 1, "hello %s", ("world",), None)
    record.source_id = "123"
    entry = json.loads(JsonFormatter().format(record))
    assert entry["message"] == "hello world"
    assert entry["source_id"] == "123"


def test_storage_key_cannot_leave_the_folder(tmp_path):
    with pytest.raises(ValueError, match="outside"):
        LocalFileStorage(tmp_path / "uploads").read("../secret.txt")
