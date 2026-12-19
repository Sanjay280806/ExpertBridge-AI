"""The S3 file store used with MinIO in the production setup (slice 6.12).

The signing is checked against the examples Amazon publishes for Signature Version 4, so a
mistake in it fails here instead of against a real bucket.
"""

from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from app.core.config import Settings
from app.services.s3_storage import S3FileStorage, StorageError

# Amazon's published example keys and time (not real credentials).
ACCESS = "AKIAIOSFODNN7EXAMPLE"
SECRET = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
WHEN = datetime(2013, 5, 24, tzinfo=UTC)
EMPTY = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def _aws_example() -> S3FileStorage:
    return S3FileStorage("https://examplebucket.s3.amazonaws.com", "examplebucket", ACCESS, SECRET)


def test_header_signature_matches_the_published_example():
    headers = _aws_example().signed_headers(
        "GET", "/test.txt", EMPTY, now=WHEN, extra={"Range": "bytes=0-9"}
    )
    assert headers["authorization"] == (
        "AWS4-HMAC-SHA256 Credential=AKIAIOSFODNN7EXAMPLE/20130524/us-east-1/s3/aws4_request, "
        "SignedHeaders=host;range;x-amz-content-sha256;x-amz-date, "
        "Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41"
    )


def test_signed_link_matches_the_published_example():
    url = _aws_example().presign_path("/test.txt", 86400, now=WHEN)
    query = parse_qs(urlsplit(url).query)
    assert query["X-Amz-Signature"] == [
        "aeeed9bbccd4d02ee5c0109b86d86835f995330da4c265957d157751f604d404"
    ]


def test_signed_links_last_five_minutes_by_default():
    store = S3FileStorage("http://minio:9000", "expertbridge", "key", "secret")
    url = store.signed_url("documents/abc.pdf", now=WHEN)
    parts = urlsplit(url)
    assert parts.path == "/expertbridge/documents/abc.pdf"
    assert parse_qs(parts.query)["X-Amz-Expires"] == ["300"]
    with pytest.raises(ValueError):
        store.signed_url("documents/abc.pdf", seconds=0)


@pytest.mark.parametrize("key", ["", "/etc/passwd", "documents/../secret.txt"])
def test_keys_cannot_leave_the_bucket(key):
    store = S3FileStorage("http://minio:9000", "expertbridge", "key", "secret")
    with pytest.raises(ValueError):
        store.signed_url(key)


def _memory_bucket() -> tuple[S3FileStorage, dict[str, bytes]]:
    objects: dict[str, bytes] = {}

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"].startswith("AWS4-HMAC-SHA256 Credential=key/")
        path = request.url.path
        if request.method == "PUT":
            objects[path] = request.content
            return httpx.Response(200)
        if request.method == "GET":
            if path not in objects:
                return httpx.Response(404)
            return httpx.Response(200, content=objects[path])
        objects.pop(path, None)
        return httpx.Response(204)

    client = httpx.Client(transport=httpx.MockTransport(handle))
    store = S3FileStorage("http://minio:9000", "expertbridge", "key", "secret", client=client)
    return store, objects


def test_save_read_and_delete_round_trip():
    store, objects = _memory_bucket()
    key = store.save("documents", "txt", b"Payments runbook")
    assert key.startswith("documents/") and key.endswith(".txt")
    assert store.read(key) == b"Payments runbook"
    store.delete(key)
    assert objects == {}
    with pytest.raises(FileNotFoundError):
        store.read(key)
    store.delete(key)  # deleting a missing file is not an error


def test_an_unreachable_store_is_reported():
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    client = httpx.Client(transport=httpx.MockTransport(fail))
    store = S3FileStorage("http://minio:9000", "expertbridge", "key", "secret", client=client)
    with pytest.raises(StorageError):
        store.save("documents", "txt", b"x")


def test_s3_storage_needs_its_settings():
    base = {
        "database_url": "postgresql+psycopg://x/y",
        "redis_url": "redis://r",
        "secret_key": "s" * 40,
        "file_storage": "s3",
    }
    with pytest.raises(ValueError, match="FILE_STORAGE=s3"):
        Settings(**base)
    settings = Settings(
        **base, s3_endpoint_url="http://minio:9000", s3_access_key="a", s3_secret_key="b"
    )
    assert settings.file_storage == "s3"


def test_secrets_can_come_from_files(tmp_path):
    from app.core.config import secrets_from_files

    secret = tmp_path / "secret_key"
    secret.write_text("x" * 40 + "\n", encoding="utf-8")
    values = secrets_from_files({"SECRET_KEY_FILE": str(secret), "OTHER_FILE": "/nowhere"})
    assert values == {"secret_key": "x" * 40}
