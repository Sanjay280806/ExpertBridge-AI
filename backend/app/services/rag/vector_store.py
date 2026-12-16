"""Storing and searching vectors, behind an interface so ChromaDB can be replaced."""

import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cached_property, partial
from typing import Protocol

_TIMEOUT_SECONDS = 15


class VectorStoreError(Exception):
    """The vector store is unreachable or rejected the request."""


@dataclass(frozen=True)
class VectorRecord:
    id: str
    vector: list[float]
    text: str
    source_id: str


@dataclass(frozen=True)
class VectorHit:
    id: str
    score: float  # cosine similarity: 1 is identical, 0 is unrelated


class VectorStore(Protocol):
    def replace_source(self, source_id: str, records: list[VectorRecord]) -> None:
        """Remove everything stored for a source, then store the new records."""
        ...

    def search(self, vector: list[float], top_k: int, source_ids: list[str]) -> list[VectorHit]:
        """Search only inside the given sources."""
        ...

    def is_reachable(self) -> bool: ...


class ChromaVectorStore:
    def __init__(self, host: str, port: int, embedding_model: str) -> None:
        self._host = host
        self._port = port
        # One collection per embedding model: vectors from different models cannot be compared.
        slug = re.sub(r"[^a-z0-9]+", "-", embedding_model.lower()).strip("-")
        self._collection_name = f"kb-{slug}"[:63].strip("-")
        self._calls = ThreadPoolExecutor(8, thread_name_prefix="chroma")

    def _run[T](self, call: Callable[[], T]) -> T:
        """Chroma's client waits without a limit, so a frozen server would block us for ever."""
        try:
            return self._calls.submit(call).result(timeout=_TIMEOUT_SECONDS)
        except Exception as exc:
            raise VectorStoreError("ChromaDB did not answer as expected") from exc

    @cached_property
    def _client(self):
        import chromadb
        from chromadb.config import Settings

        return chromadb.HttpClient(
            host=self._host, port=self._port, settings=Settings(anonymized_telemetry=False)
        )

    def _collection(self):
        return self._client.get_or_create_collection(
            self._collection_name,
            configuration={"hnsw": {"space": "cosine"}},
            embedding_function=None,
        )

    def replace_source(self, source_id: str, records: list[VectorRecord]) -> None:
        collection = self._run(self._collection)
        self._run(lambda: collection.delete(where={"source_id": source_id}))
        for start in range(0, len(records), 200):
            batch = records[start : start + 200]
            self._run(
                partial(
                    collection.add,
                    ids=[r.id for r in batch],
                    embeddings=[r.vector for r in batch],
                    documents=[r.text for r in batch],
                    metadatas=[{"source_id": r.source_id} for r in batch],
                )
            )

    def search(self, vector: list[float], top_k: int, source_ids: list[str]) -> list[VectorHit]:
        if not source_ids:
            return []
        result = self._run(
            lambda: self._collection().query(
                query_embeddings=[vector],
                n_results=top_k,
                where={"source_id": {"$in": source_ids}},
                include=["distances"],
            )
        )
        return [
            VectorHit(id=id_, score=1 - distance)
            for id_, distance in zip(result["ids"][0], result["distances"][0], strict=True)
        ]

    def is_reachable(self) -> bool:
        try:
            self._run(lambda: self._client.heartbeat())
            return True
        except VectorStoreError:
            # Forget the broken client, so that the next check connects again.
            self.__dict__.pop("_client", None)
            return False
