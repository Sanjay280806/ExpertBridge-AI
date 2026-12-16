"""Password hashing, session tokens and CSRF tokens."""

import hashlib
import hmac
import uuid
from datetime import datetime

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

SESSION_COOKIE = "eb_session"
CSRF_COOKIE = "eb_csrf"
CSRF_HEADER = "X-CSRF-Token"
_ALGORITHM = "HS256"

_hasher = PasswordHasher()  # Argon2id with the library's recommended settings
_DUMMY_HASH = _hasher.hash("used-only-to-keep-response-times-equal")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """Takes the same time when the account does not exist, so accounts cannot be guessed."""
    try:
        _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return password_hash is not None


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def _key(purpose: str) -> bytes:
    """Separate keys for separate uses, derived from one secret."""
    secret = get_settings().secret_key.get_secret_value().encode()
    return hmac.new(secret, purpose.encode(), hashlib.sha256).digest()


def create_session_token(session_id: uuid.UUID, expires_at: datetime) -> str:
    payload = {"sid": str(session_id), "exp": expires_at}
    return jwt.encode(payload, _key("session"), algorithm=_ALGORITHM)


def read_session_token(token: str) -> uuid.UUID | None:
    try:
        payload = jwt.decode(
            token, _key("session"), algorithms=[_ALGORITHM], options={"require": ["exp", "sid"]}
        )
        return uuid.UUID(payload["sid"])
    except (jwt.PyJWTError, ValueError, TypeError, AttributeError):
        return None


def csrf_token(session_id: uuid.UUID) -> str:
    return hmac.new(_key("csrf"), session_id.bytes, hashlib.sha256).hexdigest()


def csrf_matches(session_id: uuid.UUID, sent: str | None) -> bool:
    return hmac.compare_digest(csrf_token(session_id).encode(), (sent or "").encode())
