"""The search model must load from its saved copy, so that a demo works without internet."""

import sys
from types import SimpleNamespace

import pytest

from app.services.rag.embeddings import EmbeddingError, SentenceTransformerEmbeddings


@pytest.fixture
def loads(monkeypatch):
    """Replaces the real library and records every attempt to load a model."""
    attempts: list[bool] = []
    state = SimpleNamespace(attempts=attempts, saved=True, online=True)

    def load(name: str, device: str, local_files_only: bool = False):
        attempts.append(local_files_only)
        if not (state.saved if local_files_only else state.online):
            raise OSError("not available")
        return SimpleNamespace(name=name)

    library = SimpleNamespace(SentenceTransformer=load)
    monkeypatch.setitem(sys.modules, "sentence_transformers", library)
    return state


def test_a_saved_model_is_used_without_the_internet(loads):
    loads.online = False
    embeddings = SentenceTransformerEmbeddings("demo-model")
    assert embeddings.load().name == "demo-model"
    embeddings.load()
    assert loads.attempts == [True]


def test_a_missing_model_is_downloaded(loads):
    loads.saved = False
    assert SentenceTransformerEmbeddings("demo-model").load().name == "demo-model"
    assert loads.attempts == [True, False]


def test_no_saved_model_and_no_internet_is_reported(loads):
    loads.saved = loads.online = False
    with pytest.raises(EmbeddingError):
        SentenceTransformerEmbeddings("demo-model").load()
