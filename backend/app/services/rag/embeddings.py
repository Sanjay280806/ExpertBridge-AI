"""Turning text into vectors, behind an interface so the model can change."""

import logging
import threading
from typing import Protocol

logger = logging.getLogger("app.rag.embeddings")


class EmbeddingError(Exception):
    """The embedding model could not be loaded or used."""


class EmbeddingProvider(Protocol):
    model: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class SentenceTransformerEmbeddings:
    """Runs on the CPU. The model is downloaded once and kept in a Docker volume."""

    def __init__(self, model: str) -> None:
        self.model = model
        # The multilingual E5 models (slice 7.6) were trained with these words before each text.
        e5 = "e5" in model.lower().rsplit("/", 1)[-1].split("-")
        self._query, self._passage = ("query: ", "passage: ") if e5 else ("", "")
        self._loaded = None
        self._lock = threading.Lock()

    def load(self):
        with self._lock:
            if self._loaded is None:
                try:
                    from sentence_transformers import SentenceTransformer

                    logger.info("Loading embedding model", extra={"model": self.model})
                    try:
                        # The saved copy comes first. Asking the download site whether it is
                        # current costs minutes when there is no internet connection.
                        self._loaded = SentenceTransformer(
                            self.model, device="cpu", local_files_only=True
                        )
                    except Exception:
                        logger.info("No complete saved copy, so the model is downloaded")
                        self._loaded = SentenceTransformer(self.model, device="cpu")
                except Exception as exc:
                    raise EmbeddingError(f"Could not load {self.model}") from exc
        return self._loaded

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._encode([f"{self._passage}{text}" for text in texts])

    def _encode(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self.load()
        try:
            with self._lock:
                return model.encode(
                    texts, normalize_embeddings=True, batch_size=16, show_progress_bar=False
                ).tolist()
        except Exception as exc:
            raise EmbeddingError("The text could not be embedded") from exc

    def embed_query(self, text: str) -> list[float]:
        return self._encode([f"{self._query}{text}"])[0]
