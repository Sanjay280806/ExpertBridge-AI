"""Application settings, read from environment variables and validated at startup."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER_SECRET = "replace-with-a-long-random-secret"  # noqa: S105 - the example value we reject
# Public demo accounts. They are refused in production.
DEMO_DOMAIN = "demo.expertbridge.example"
# File types this version can read.
SUPPORTED_UPLOAD_TYPES = ("pdf", "docx", "txt", "md")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "ExpertBridge AI"
    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"

    # Required: the application refuses to start without these.
    database_url: str
    redis_url: str
    secret_key: SecretStr

    # The login cookie lives this long. While the user is active, it is renewed with the refresh
    # token, so work is not interrupted.
    access_token_expire_minutes: int = Field(default=30, ge=1)
    # A session ends after this long without any activity ...
    refresh_token_expire_minutes: int = Field(default=480, ge=5)
    # ... and always after this long, even with activity.
    session_max_hours: int = Field(default=168, ge=1)
    # How long an invitation link works (slice 6.1).
    invitation_expire_hours: int = Field(default=72, ge=1, le=720)
    # How long a password reset link works (slice 6.2).
    password_reset_expire_hours: int = Field(default=24, ge=1, le=168)

    llm_provider: Literal["local", "gemini", "fake"] = "local"
    local_llm_base_url: str = ""
    local_llm_model: str = ""
    local_llm_api_key: SecretStr = SecretStr("")
    local_llm_reasoning_effort: Literal["off", "low", "high", "xhigh"] = "low"
    local_llm_max_tokens: int = Field(default=4096, ge=256)
    # The model may be asked twice, and the website ends every request after 300 seconds.
    llm_timeout_seconds: float = Field(default=120, gt=0, le=140)
    # Questions and company passages are sent to Google when LLM_PROVIDER=gemini.
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = ""
    gemini_reasoning_effort: Literal["off", "low", "high", "xhigh"] = "low"
    gemini_max_tokens: int = Field(default=4096, ge=256)

    embedding_model: str = "sentence-transformers/multi-qa-MiniLM-L6-cos-v1"
    vector_store: Literal["chroma"] = "chroma"
    chroma_host: str = "localhost"
    chroma_port: int = 8001

    # A cross-encoder that sorts the found passages again (slice 7.3), such as
    # cross-encoder/ms-marco-MiniLM-L6-v2. Empty: no reranking.
    reranker_model: str = ""

    # Email (slice 7.7). Off until SMTP_HOST and EMAIL_FROM are set.
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    email_from: str = ""
    # Demo accounts have made-up addresses. Only for a local test inbox such as Mailpit.
    email_demo_accounts: bool = False

    upload_directory: Path = Path("./.local/uploads")
    # "local" keeps files in UPLOAD_DIRECTORY; "s3" uses a private bucket, such as MinIO (6.12).
    file_storage: Literal["local", "s3"] = "local"
    s3_endpoint_url: str = ""
    s3_bucket: str = "expertbridge"
    s3_region: str = "us-east-1"
    s3_access_key: SecretStr = SecretStr("")
    s3_secret_key: SecretStr = SecretStr("")
    # The website passes on at most 25 MB (next.config.ts), and its form stops files above 20 MB.
    max_upload_size_mb: int = Field(default=20, ge=1, le=20)
    allowed_upload_types: str = "pdf,docx,txt,md"

    ai_retrieval_top_k: int = Field(default=5, ge=1, le=20)
    # Recent messages of a conversation sent to the model as they are. Older ones become one line.
    ai_max_context_messages: int = Field(default=12, ge=0, le=50)
    ai_max_context_chars: int = Field(default=6000, ge=500, le=40000)
    # After this many questions in a row without a clear answer, a mentor is recommended.
    ai_unresolved_attempts: int = Field(default=3, ge=2, le=10)
    ai_min_relevance: float = Field(default=0.35, ge=0, le=1)
    ai_chunk_size: int = Field(default=800, ge=200)
    ai_chunk_overlap: int = Field(default=120, ge=0)

    # After the model server could not be reached, questions in the next seconds get the
    # "not available" message at once instead of waiting. 0 turns this off.
    ai_outage_pause_seconds: int = Field(default=30, ge=0, le=600)
    # The longest question that can be sent to the assistant.
    max_question_chars: int = Field(default=4000, ge=200, le=20000)
    rate_limit_chat_per_minute: int = Field(default=10, ge=1)
    rate_limit_login_per_minute: int = Field(default=5, ge=1)
    rate_limit_upload_per_minute: int = Field(default=10, ge=1)
    # Proxies whose X-Forwarded-For header is believed, as addresses or ranges separated by
    # commas (slice 6.11). Empty: the direct peer is the client.
    trusted_proxies: str = ""

    @field_validator("embedding_model", mode="before")
    @classmethod
    def _default_embedding_model(cls, value: str | None) -> str:
        return value or "sentence-transformers/multi-qa-MiniLM-L6-cos-v1"

    @field_validator("local_llm_base_url")
    @classmethod
    def _clean_base_url(cls, value: str) -> str:
        """Accept a short address such as 192.168.1.50:8000 and complete it."""
        value = value.strip().rstrip("/")
        if not value:
            return ""
        if "://" not in value:
            value = f"http://{value}"
        parts = urlsplit(value)
        try:
            valid = parts.scheme in ("http", "https") and parts.hostname and parts.port != 0
        except ValueError:  # the port is not a number
            valid = False
        if not valid:
            raise ValueError("LOCAL_LLM_BASE_URL must be an address such as http://server:8000/v1")
        return value if parts.path else f"{value}/v1"

    @model_validator(mode="after")
    def _check_consistency(self) -> "Settings":
        secret = self.secret_key.get_secret_value()
        if len(secret) < 32:
            raise ValueError("SECRET_KEY must have at least 32 characters")
        if self.ai_chunk_overlap >= self.ai_chunk_size:
            raise ValueError("AI_CHUNK_OVERLAP must be smaller than AI_CHUNK_SIZE")
        if self.file_storage == "s3" and not (
            self.s3_endpoint_url
            and self.s3_access_key.get_secret_value()
            and self.s3_secret_key.get_secret_value()
        ):
            raise ValueError(
                "FILE_STORAGE=s3 needs S3_ENDPOINT_URL, S3_ACCESS_KEY and S3_SECRET_KEY"
            )
        if self.smtp_host and not self.email_from:
            raise ValueError("SMTP_HOST needs EMAIL_FROM, the address that email comes from")
        if self.app_env == "production":
            if self.smtp_user and self.smtp_security == "none":
                raise ValueError("SMTP_SECURITY=none would send the mail password unprotected")
            if secret == PLACEHOLDER_SECRET:
                raise ValueError("SECRET_KEY still has the example value")
            if self.llm_provider == "fake":
                raise ValueError("LLM_PROVIDER=fake is not allowed in production")
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def upload_types(self) -> list[str]:
        wanted = [item.strip().lower() for item in self.allowed_upload_types.split(",")]
        return [item for item in wanted if item in SUPPORTED_UPLOAD_TYPES]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


# In the production setup, secrets come from files (Docker secrets) instead of the environment:
# NAME_FILE=/run/secrets/name sets NAME from that file (slice 6.12).
SECRET_FILE_SETTINGS = (
    "secret_key",
    "database_url",
    "local_llm_api_key",
    "gemini_api_key",
    "s3_access_key",
    "s3_secret_key",
    "smtp_password",
)


def secrets_from_files(environ: dict[str, str]) -> dict[str, str]:
    values = {}
    for name in SECRET_FILE_SETTINGS:
        path = environ.get(f"{name.upper()}_FILE")
        if path:
            values[name] = Path(path).read_text(encoding="utf-8").strip()
    return values


@lru_cache
def get_settings() -> Settings:
    return Settings(**secrets_from_files(dict(os.environ)))
