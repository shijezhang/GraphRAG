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


class _FakeDense:
    def __init__(self, load_error: Exception | None = None):
        self.loaded = False
        self.indexed = False
        self.expected_chunks = None
        self.load_error = load_error

    def load(self, path, expected_chunks=None):
        self.loaded = True
        self.expected_chunks = expected_chunks
        if self.load_error is not None:
            raise self.load_error

    def index(self, chunks):
        self.indexed = True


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
        assert retriever.router.llm is not None
        assert retriever.router.llm.cache_dir == tmp_path / ".llm_cache"


class TestDenseIndexSelection:
    def _settings(self, tmp_path) -> Settings:
        return Settings(llm={"api_key": "sk-test"}, paths={"processed_data": tmp_path})

    def _index(self, tmp_path, settings: Settings, dense: _FakeDense):
        chunks_path = tmp_path / "chunks.json"
        Chunk.save_to_json([_chunk(0)], chunks_path)
        retriever = HybridRetriever(settings)
        retriever._dense = dense
        retriever.index_from_files(
            chunks_path=chunks_path,
            graph_path=tmp_path / "missing-graph.json",
            communities_path=tmp_path / "missing-communities.json",
            use_dense=True,
        )
        return retriever

    def test_loads_persisted_index(self, tmp_path):
        settings = self._settings(tmp_path)
        dense_dir = settings.paths.dense_dir
        dense_dir.mkdir(parents=True)
        (dense_dir / "dense.index").write_text("stub", encoding="utf-8")
        dense = _FakeDense()

        self._index(tmp_path, settings, dense)

        assert dense.loaded is True
        assert dense.indexed is False
        assert [chunk.content for chunk in dense.expected_chunks] == ["chunk-0"]

    def test_builds_when_no_persisted_index(self, tmp_path):
        settings = self._settings(tmp_path)
        dense = _FakeDense()

        self._index(tmp_path, settings, dense)

        assert dense.indexed is True
        assert dense.loaded is False

    def test_rebuilds_when_persisted_index_does_not_match(self, tmp_path):
        settings = self._settings(tmp_path)
        dense_dir = settings.paths.dense_dir
        dense_dir.mkdir(parents=True)
        (dense_dir / "dense.index").write_text("stub", encoding="utf-8")
        dense = _FakeDense(load_error=ValueError("fingerprint mismatch"))

        self._index(tmp_path, settings, dense)

        assert dense.loaded is True
        assert dense.indexed is True
