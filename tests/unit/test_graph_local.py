"""Unit tests for GraphLocalRetriever entity matching and chunk mapping."""

from __future__ import annotations

import json

import networkx as nx

from src.config import GraphLocalConfig
from src.document.chunker import Chunk
from src.retrieval.graph_local import GraphLocalRetriever


def _chunk(index: int) -> Chunk:
    return Chunk(content=f"chunk-{index}", metadata={"source": "doc"}, chunk_index=index)


def _retriever(graph: nx.Graph, chunks: list[Chunk]) -> GraphLocalRetriever:
    retriever = GraphLocalRetriever(GraphLocalConfig(max_hops=1, top_k=10))
    retriever.index(graph, chunks)
    return retriever


class TestGraphLocalRetriever:
    def test_collects_node_edge_and_neighbor_chunks(self):
        graph = nx.Graph()
        graph.add_node("apple", name="Apple", type="ORG", description="", source_chunks=[0, 1])
        graph.add_node("google", name="Google", type="ORG", description="", source_chunks=[2])
        graph.add_edge("apple", "google", relation="related", description="", source_chunks=[1])

        results = _retriever(graph, [_chunk(i) for i in range(3)]).search("Apple")

        assert {chunk.chunk_index for chunk, _ in results} == {0, 1, 2}

    def test_supports_string_encoded_source_chunks(self):
        """GraphML loading stores list attributes as JSON strings."""
        graph = nx.Graph()
        graph.add_node(
            "apple",
            name="Apple",
            type="ORG",
            description="",
            source_chunks=json.dumps([0]),
        )

        results = _retriever(graph, [_chunk(0)]).search("Apple")

        assert [chunk.chunk_index for chunk, _ in results] == [0]

    def test_unknown_entity_returns_empty(self):
        graph = nx.Graph()
        graph.add_node("apple", name="Apple", type="ORG", description="", source_chunks=[0])

        assert _retriever(graph, [_chunk(0)]).search("zzz") == []
