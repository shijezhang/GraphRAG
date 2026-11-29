"""Regression tests for GLOBAL retrieval's community pre-filter."""

from __future__ import annotations

from src.config import GraphGlobalConfig, LLMConfig
from src.graph.community import Community
from src.retrieval.graph_global import GraphGlobalRetriever
from tests.helpers import MockLLMClient


def _retriever() -> GraphGlobalRetriever:
    return GraphGlobalRetriever(
        GraphGlobalConfig(community_level=0, top_k=5),
        LLMConfig(api_key="sk-test"),
        llm=MockLLMClient(),
    )


class TestChinesePrefilter:
    def test_matching_community_survives_top_n_cutoff(self):
        """The old .split() tokenizer scored every Chinese query at zero."""
        communities = [Community(id=i, level=1, title=f"主题{i}", summary="一般内容") for i in range(61)]
        communities[60] = Community(
            id=60,
            level=1,
            title="投资策略",
            summary="价值投资与成长投资的比较",
        )
        retriever = _retriever()
        retriever.index([communities])

        filtered = retriever._prefilter_communities("价值投资策略", communities)

        assert len(filtered) == 60
        assert any(community.id == 60 for community in filtered)


class TestEmptyCommunities:
    def test_search_without_communities_returns_message(self):
        retriever = _retriever()

        assert "没有可用的社区摘要" in retriever.search("任何问题")
