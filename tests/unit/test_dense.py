"""Unit tests for DenseRetriever index persistence (fake embedding model)."""

from __future__ import annotations

import numpy as np
import pytest

from src.config import DenseRetrievalConfig, EmbeddingConfig
from src.document.chunker import Chunk
from src.retrieval.dense import DenseRetriever


class _FakeModel:
    def encode(self, texts, batch_size=32, show_progress_bar=False):
        vectors = []
        for text in texts:
            lower = text.lower()
            if "apple" in lower:
                vectors.append([1.0, 0.0])
            elif "google" in lower:
                vectors.append([0.0, 1.0])
            else:
                vectors.append([1.0, 1.0])
        return np.array(vectors, dtype=np.float32)


def _retriever() -> DenseRetriever:
    retriever = DenseRetriever(EmbeddingConfig(), DenseRetrievalConfig(top_k=2))
    retriever._model = _FakeModel()
    return retriever


class TestDensePersistence:
    def test_index_search_save_load_roundtrip(self, tmp_path):
        chunks = [
            Chunk(content="apple", metadata={"source": "a"}, chunk_index=0),
            Chunk(content="google", metadata={"source": "g"}, chunk_index=1),
        ]
        retriever = _retriever()
        retriever.index(chunks)

        assert retriever.chunk_count == 2
        assert retriever.search("apple")[0][0].content == "apple"

        retriever.save(tmp_path)
        loaded = _retriever()
        loaded.load(tmp_path)

        assert loaded.chunk_count == 2
        assert loaded.search("google")[0][0].content == "google"

    def test_index_rejects_empty_chunks(self):
        with pytest.raises(ValueError, match="empty chunks"):
            _retriever().index([])

    def test_load_rejects_same_count_different_chunks(self, tmp_path):
        retriever = _retriever()
        retriever.index(
            [
                Chunk(content="apple", metadata={"source": "a"}, chunk_index=0),
                Chunk(content="google", metadata={"source": "g"}, chunk_index=1),
            ]
        )
        retriever.save(tmp_path)
        different = [
            Chunk(content="banana", metadata={"source": "b"}, chunk_index=0),
            Chunk(content="cherry", metadata={"source": "c"}, chunk_index=1),
        ]

        with pytest.raises(ValueError, match="different chunks"):
            _retriever().load(tmp_path, expected_chunks=different)

    def test_load_rejects_embedding_model_mismatch(self, tmp_path):
        retriever = _retriever()
        retriever.index([Chunk(content="apple", metadata={}, chunk_index=0)])
        retriever.save(tmp_path)
        other = DenseRetriever(EmbeddingConfig(model="other-model"), DenseRetrievalConfig(top_k=2))
        other._model = _FakeModel()

        with pytest.raises(ValueError, match="model"):
            other.load(tmp_path)

    def test_load_rejects_missing_metadata(self, tmp_path):
        retriever = _retriever()
        retriever.index([Chunk(content="apple", metadata={}, chunk_index=0)])
        retriever.save(tmp_path)
        (tmp_path / "dense_meta.json").unlink()

        with pytest.raises(ValueError, match="dense_meta"):
            _retriever().load(tmp_path)

    def test_load_rejects_index_chunk_count_mismatch(self, tmp_path):
        retriever = _retriever()
        retriever.index([Chunk(content="apple", metadata={}, chunk_index=0)])
        retriever.save(tmp_path)
        Chunk.save_to_json(
            [
                Chunk(content="apple", metadata={}, chunk_index=0),
                Chunk(content="google", metadata={}, chunk_index=1),
            ],
            tmp_path / "dense_chunks.json",
        )

        with pytest.raises(ValueError, match="vectors"):
            _retriever().load(tmp_path)
