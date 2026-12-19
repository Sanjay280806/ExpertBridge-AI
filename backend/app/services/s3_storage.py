"""File storage in an S3-compatible bucket, such as MinIO in the production setup (slice 6.12).

Requests are signed with AWS Signature Version 4, written here with httpx so that no extra package
is needed. The bucket is private: the application reads files and passes them on only after its own
access check. `signed_url` gives a link that works for a few minutes, for operators and tools.
"""

import hashlib
import hmac
import uuid
from datetime import UTC, datetime
from urllib.parse import quote, urlsplit

import httpx

_EMPTY_HASH = hashlib.sha256(b"").hexdigest()
SIGNED_URL_SECONDS = 300


class StorageError(RuntimeError):
    """The bucket refused a request or could not be reached."""


def _sign(key: bytes, text: str) -> bytes:
    return hmac.new(key, text.encode(), hashlib.sha256).digest()


def _quote(value: str, safe: str = "-_.~") -> str:
    return quote(value, safe=safe)


class S3FileStorage:
    def __init__(
        self,
        endpoint: str,
        bucket: str,
        access_key: str,
        secret_key: str,
        region: str = "us-east-1",
        *,
        client: httpx.Client | None = None,
        timeout: float = 30,
    ) -> None:
        self._endpoint = endpoint.rstrip("/")
        self._host = urlsplit(self._endpoint).netloc
        self._bucket = bucket
        self._access_key = access_key
        self._secret_key = secret_key
        self._region = region
        self._client = client or httpx.Client(timeout=timeout)

    # --- signing -------------------------------------------------------------------------------

    def _path(self, key: str) -> str:
        if not key or key.startswith("/") or ".." in key.split("/"):
            raise ValueError("Storage key is not valid")
        return f"/{_quote(self._bucket)}/{_quote(key, safe='-_.~/')}"

    def _scope(self, day: str) -> str:
        return f"{day}/{self._region}/s3/aws4_request"

    def _signature(self, day: str, string_to_sign: str) -> str:
        key = _sign(f"AWS4{self._secret_key}".encode(), day)
        for part in (self._region, "s3", "aws4_request"):
            key = _sign(key, part)
        return hmac.new(key, string_to_sign.encode(), hashlib.sha256).hexdigest()

    def _string_to_sign(self, stamp: str, day: str, canonical: str) -> str:
        digest = hashlib.sha256(canonical.encode()).hexdigest()
        return f"AWS4-HMAC-SHA256\n{stamp}\n{self._scope(day)}\n{digest}"

    def signed_headers(
        self,
        method: str,
        path: str,
        payload_hash: str,
        now: datetime | None = None,
        extra: dict[str, str] | None = None,
    ) -> dict[str, str]:
        moment = now or datetime.now(UTC)
        stamp = moment.strftime("%Y%m%dT%H%M%SZ")
        day = stamp[:8]
        headers = {
            "host": self._host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": stamp,
            **{name.lower(): value.strip() for name, value in (extra or {}).items()},
        }
        names = sorted(headers)
        canonical_headers = "".join(f"{name}:{headers[name]}\n" for name in names)
        signed = ";".join(names)
        canonical = f"{method}\n{path}\n\n{canonical_headers}\n{signed}\n{payload_hash}"
        signature = self._signature(day, self._string_to_sign(stamp, day, canonical))
        headers["authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={self._access_key}/{self._scope(day)}, "
            f"SignedHeaders={signed}, Signature={signature}"
        )
        del headers["host"]
        return headers

    def signed_url(
        self, key: str, seconds: int = SIGNED_URL_SECONDS, now: datetime | None = None
    ) -> str:
        """A GET link that stops working after `seconds` (5 minutes by default)."""
        return self.presign_path(self._path(key), seconds, now)

    def presign_path(self, path: str, seconds: int, now: datetime | None = None) -> str:
        if not 1 <= seconds <= 604800:
            raise ValueError("A signed link lasts between 1 second and 7 days")
        moment = now or datetime.now(UTC)
        stamp = moment.strftime("%Y%m%dT%H%M%SZ")
        day = stamp[:8]
        query = {
            "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
            "X-Amz-Credential": f"{self._access_key}/{self._scope(day)}",
            "X-Amz-Date": stamp,
            "X-Amz-Expires": str(seconds),
            "X-Amz-SignedHeaders": "host",
        }
        canonical_query = "&".join(f"{_quote(k)}={_quote(v)}" for k, v in sorted(query.items()))
        canonical = f"GET\n{path}\n{canonical_query}\nhost:{self._host}\n\nhost\nUNSIGNED-PAYLOAD"
        signature = self._signature(day, self._string_to_sign(stamp, day, canonical))
        return f"{self._endpoint}{path}?{canonical_query}&X-Amz-Signature={signature}"

    # --- FileStorage ---------------------------------------------------------------------------

    def _send(self, method: str, key: str, data: bytes = b"") -> httpx.Response:
        path = self._path(key)
        payload_hash = hashlib.sha256(data).hexdigest() if data else _EMPTY_HASH
        headers = self.signed_headers(method, path, payload_hash)
        try:
            response = self._client.request(
                method, f"{self._endpoint}{path}", content=data or None, headers=headers
            )
        except httpx.HTTPError as exc:
            raise StorageError("The file store could not be reached") from exc
        return response

    def save(self, folder: str, extension: str, data: bytes) -> str:
        key = f"{folder}/{uuid.uuid4().hex}.{extension}"
        response = self._send("PUT", key, data)
        if response.status_code != 200:
            raise StorageError(f"The file store refused the file ({response.status_code})")
        return key

    def read(self, key: str) -> bytes:
        response = self._send("GET", key)
        if response.status_code == 404:
            raise FileNotFoundError(key)
        if response.status_code != 200:
            raise StorageError(f"The file store refused the request ({response.status_code})")
        return response.content

    def delete(self, key: str) -> None:
        response = self._send("DELETE", key)
        # Deleting a missing file is not an error, as with the local store.
        if response.status_code not in (200, 204, 404):
            raise StorageError(f"The file store refused the request ({response.status_code})")
