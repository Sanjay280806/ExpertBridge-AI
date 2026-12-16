"""Structured JSON logs with request IDs and redaction of secrets.

Request and response bodies are never logged, so private conversations stay out of the logs.
"""

import json
import logging
import re
from contextvars import ContextVar
from datetime import UTC, datetime

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_STANDARD_FIELDS = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime", "taskName"}
_MAX_LENGTH = 10_000
# Repeats have an upper limit, so that a long text from outside cannot keep the API busy.
_REDACTIONS = [
    (re.compile(r"(?i)\b(bearer|basic)\s+[\w.~+/=-]+"), r"\1 [redacted]"),
    (
        re.compile(
            r"(?i)([\"']?[\w-]{0,40}(?:password|passwd|secret|token|api[_-]?key|authorization|cookie)"
            r"[\w-]{0,40}[\"']?\s{0,5}[:=]\s{0,5})(\"[^\"]*\"|'[^']*'|[^\s,;}&]+)"
        ),
        r"\1[redacted]",
    ),
    (re.compile(r"(\b\w{1,30}://[^\s:/@]{1,200}:)[^\s@]{1,500}@"), r"\1[redacted]@"),
    (re.compile(r"\beyJ[\w-]{1,2000}\.[\w-]{1,2000}\.[\w-]+"), "[redacted]"),
]
# PostgreSQL repeats the values of the affected row here, for example a whole ticket text.
_DATABASE_VALUES = re.compile(
    r"^(DETAIL|CONTEXT):.*?(?=^\[SQL: |^The above exception was |^Traceback |\Z)",
    re.DOTALL | re.MULTILINE,
)


def redact(text: str) -> str:
    text = _DATABASE_VALUES.sub(r"\1: [redacted]\n", text)
    if len(text) > _MAX_LENGTH:
        # The end of a stack trace says the most.
        text = f"[shortened] {text[-_MAX_LENGTH:]}"
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": redact(record.getMessage()),
        }
        if request_id := request_id_var.get():
            entry["request_id"] = request_id
        for key, value in record.__dict__.items():
            if key not in _STANDARD_FIELDS and not key.startswith("_"):
                entry[key] = redact(value) if isinstance(value, str) else value
        if record.exc_info:
            entry["exception"] = redact(self.formatException(record.exc_info))
        return json.dumps(entry, default=str, ensure_ascii=False)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers = []
        logging.getLogger(name).propagate = True
    # Our own middleware writes one access line per request, without query strings.
    logging.getLogger("uvicorn.access").disabled = True
    for name in ("httpx", "httpx2", "httpcore", "chromadb", "sentence_transformers", "urllib3"):
        logging.getLogger(name).setLevel(logging.WARNING)
