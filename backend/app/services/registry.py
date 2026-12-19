"""Creates the configured adapters. Tests replace them with `override`."""

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from app.core.config import get_settings
from app.services.ai.fake_provider import FakeProvider
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.local_provider import LocalProvider
from app.services.ai.provider import LLMProvider, UnconfiguredProvider
from app.services.files import FileStorage, LocalFileStorage
from app.services.rag.embeddings import (
    EmbeddingError,
    EmbeddingProvider,
    SentenceTransformerEmbeddings,
)
from app.services.rag.rerank import CrossEncoderReranker, Reranker, RerankError
from app.services.rag.vector_store import ChromaVectorStore, VectorStore

logger = logging.getLogger("app")

_overrides: dict[str, Any] = {}


@contextmanager
def override(**adapters: Any) -> Iterator[None]:
    previous = dict(_overrides)
    _overrides.update(adapters)
    try:
        yield
    finally:
        _overrides.clear()
        _overrides.update(previous)


@lru_cache
def _build_llm() -> LLMProvider:
    s = get_settings()
    if s.llm_provider == "fake":
        return FakeProvider()
    if s.llm_provider == "gemini":
        if not s.gemini_api_key.get_secret_value() or not s.gemini_model:
            return UnconfiguredProvider(
                "gemini",
                "The AI assistant has not been set up yet. An administrator needs to add the "
                "Gemini API key and model name to the application settings.",
            )
        return GeminiProvider(
            api_key=s.gemini_api_key.get_secret_value(),
            model=s.gemini_model,
            reasoning_effort=s.gemini_reasoning_effort,
            max_tokens=s.gemini_max_tokens,
            timeout=s.llm_timeout_seconds,
        )
    if not s.local_llm_base_url or not s.local_llm_model:
        return UnconfiguredProvider(
            "local",
            "The AI assistant has not been set up yet. An administrator needs to add the "
            "address and name of the AI model to the application settings.",
        )
    return LocalProvider(
        base_url=s.local_llm_base_url,
        model=s.local_llm_model,
        api_key=s.local_llm_api_key.get_secret_value(),
        reasoning_effort=s.local_llm_reasoning_effort,
        max_tokens=s.local_llm_max_tokens,
        timeout=s.llm_timeout_seconds,
    )


@lru_cache
def _build_embeddings() -> EmbeddingProvider:
    return SentenceTransformerEmbeddings(get_settings().embedding_model)


@lru_cache
def _build_reranker() -> Reranker | None:
    model = get_settings().reranker_model.strip()
    return CrossEncoderReranker(model) if model else None


@lru_cache
def _build_vector_store() -> VectorStore:
    s = get_settings()
    return ChromaVectorStore(s.chroma_host, s.chroma_port, s.embedding_model)


@lru_cache
def _build_storage() -> FileStorage:
    s = get_settings()
    if s.file_storage == "s3":
        from app.services.s3_storage import S3FileStorage

        return S3FileStorage(
            s.s3_endpoint_url,
            s.s3_bucket,
            s.s3_access_key.get_secret_value(),
            s.s3_secret_key.get_secret_value(),
            s.s3_region,
        )
    return LocalFileStorage(s.upload_directory)


def llm() -> LLMProvider:
    return _overrides.get("llm") or _build_llm()


def embeddings() -> EmbeddingProvider:
    return _overrides.get("embeddings") or _build_embeddings()


def reranker() -> Reranker | None:
    """None when the order of the search is kept (slice 7.3). It can be replaced by None too."""
    return _overrides["reranker"] if "reranker" in _overrides else _build_reranker()


def vector_store() -> VectorStore:
    return _overrides.get("vector_store") or _build_vector_store()


def storage() -> FileStorage:
    return _overrides.get("storage") or _build_storage()


def warm_up_search() -> None:
    """Load the search model in the background, so the first question or document is not slow."""

    def load() -> None:
        provider = embeddings()
        if isinstance(provider, SentenceTransformerEmbeddings):
            try:
                provider.load()
            except EmbeddingError:
                logger.warning("The search model could not be loaded yet", exc_info=True)
        sorter = reranker()
        if isinstance(sorter, CrossEncoderReranker):
            try:
                sorter.load()
            except RerankError:
                logger.warning("The reranking model could not be loaded yet", exc_info=True)

    threading.Thread(target=load, daemon=True).start()
