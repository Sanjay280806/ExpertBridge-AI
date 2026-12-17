"""Remembers for a short time that the model server could not be reached.

Without this, every question during an outage waits for its own connection attempts to fail. With
it, the next questions get the same clear message at once, and the question is still saved, so the
asker can send it to a mentor. An answer is never made up.
"""

import threading
import time

from app.core.config import get_settings
from app.services.ai.provider import AIUnavailable

# Failures that mean the server is down or unreachable, not that one question went wrong.
_SERVER_DOWN = {"ConnectError", "ConnectTimeout", "HTTP 502", "HTTP 503", "HTTP 504"}
_MESSAGE = "The AI assistant is not available right now."


class OutageMemory:
    def __init__(self) -> None:
        self._until = 0.0
        self._lock = threading.Lock()

    def check(self) -> None:
        """Raise at once while the server is known to be down."""
        if time.monotonic() < self._until:
            raise AIUnavailable(_MESSAGE, diagnostic="model server recently unreachable")

    def failed(self, error: AIUnavailable) -> None:
        seconds = get_settings().ai_outage_pause_seconds
        if seconds and error.diagnostic in _SERVER_DOWN:
            with self._lock:
                self._until = time.monotonic() + seconds

    def worked(self) -> None:
        with self._lock:
            self._until = 0.0


outage = OutageMemory()
