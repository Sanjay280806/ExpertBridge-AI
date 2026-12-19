"""Sorting found passages again with a model that reads question and passage together (slice 7.3).

The search compares the question with each passage through one number per text, which is fast but
coarse. A cross-encoder reads both at once and judges better, but is too slow for every passage, so
it only sorts the candidates that the search found. It never adds a passage, so it cannot change
what somebody may read.

Off unless RERANKER_MODEL is set. Compare first, and keep it only if the results are better:

    docker compose exec backend python -m app.evaluation --compare-reranker MODEL
"""

import logging
import threading
from typing import Protocol

logger = logging.getLogger("app.rag.rerank")


class RerankError(Exception):
    """The reranking model could not be loaded or used. The order of the search is then kept."""


class Reranker(Protocol):
    model: str

    def scores(self, question: str, passages: list[str]) -> list[float]:
        """One number per passage. A higher one fits the question better."""
        ...


class CrossEncoderReranker:
    """Runs on the CPU. The model is downloaded once and kept with the search model."""

    def __init__(self, model: str) -> None:
        self.model = model
        self._loaded = None
        self._lock = threading.Lock()

    def load(self):
        with self._lock:
            if self._loaded is None:
                try:
                    from sentence_transformers import CrossEncoder

                    logger.info("Loading reranking model", extra={"model": self.model})
                    try:
                        self._loaded = CrossEncoder(self.model, device="cpu", local_files_only=True)
                    except Exception:
                        logger.info("No complete saved copy, so the model is downloaded")
                        self._loaded = CrossEncoder(self.model, device="cpu")
                except Exception as exc:
                    raise RerankError(f"Could not load {self.model}") from exc
        return self._loaded

    def scores(self, question: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        model = self.load()
        try:
            with self._lock:
                found = model.predict(
                    [(question, passage) for passage in passages],
                    batch_size=16,
                    show_progress_bar=False,
                )
            return [float(score) for score in found]
        except Exception as exc:
            raise RerankError("The passages could not be compared") from exc
