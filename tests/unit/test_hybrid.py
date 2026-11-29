"""Unit tests for HybridRetriever's local fusion cutoff."""

from __future__ import annotations

from src.config import Settings
from src.document.chunker import Chunk
from src.retrieval.hybrid import HybridRetriever


class _FakeSparse:
    def __init__(self, hits):
        self.hits = hits

    def search(self, query: str):
        return self.hits


class _FakeGraphLocal:
    def __init__(self, hits):
        self.hits = hits

    def search(self, query: str):
        return self.hits


def _chunk(index: int) -> Chunk:
    return Chunk(content=f"chunk-{index}", metadata={}, chunk_index=index)


class TestLocalFusion:
    def test_final_top_k_comes_from_fusion_not_dense(self, tmp_path):
        settings = Settings(
            llm={"api_key": "sk-test"},
            retrieval={"fusion": {"top_k": 2}, "dense": {"top_k": 1}},
            paths={"processed_data": tmp_path},
        )
        retriever = HybridRetriever(settings)
        retriever._indexed = True
        chunks = [_chunk(i) for i in range(3)]
        retriever.sparse = _FakeSparse([(chunk, 1.0) for chunk in chunks])
        retriever.graph_local = _FakeGraphLocal([])

        result = retriever.search("普通问题")

        assert result.query_type.value == "local"
        assert len(result.chunks) == 2

    def test_router_llm_mode_follows_config(self, tmp_path):
        settings = Settings(
            llm={"api_key": "sk-test"},
            retrieval={"router": {"use_llm": True}},
            paths={"processed_data": tmp_path},
        )

        retriever = HybridRetriever(settings)

        assert retriever.router.use_llm is True
