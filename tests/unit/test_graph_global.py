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

    def test_prefilter_uses_the_requested_level_index(self):
        level0 = [Community(id=1000 + i, level=0, title=f"主题{i}", summary="一般内容") for i in range(61)]
        level1 = [Community(id=2000 + i, level=1, title=f"主题{i}", summary="一般内容") for i in range(61)]
        level1[60] = Community(id=9999, level=1, title="投资策略", summary="价值投资")
        retriever = _retriever()
        retriever.index([level0, level1])

        filtered_level1 = retriever._prefilter_communities("价值投资策略", level1, level=1)
        filtered_level0 = retriever._prefilter_communities("价值投资策略", level0, level=0)

        assert any(community.id == 9999 for community in filtered_level1)
        assert all(community.id != 9999 for community in filtered_level0)

    def test_prefilter_top_n_comes_from_config(self):
        communities = [
            Community(id=0, level=0, title="主题0", summary="一般内容"),
            Community(id=1, level=0, title="主题1", summary="一般内容"),
            Community(id=2, level=0, title="投资策略", summary="价值投资"),
        ]
        retriever = GraphGlobalRetriever(
            GraphGlobalConfig(community_level=0, prefilter_top_n=2),
            LLMConfig(api_key="sk-test"),
            llm=MockLLMClient(),
        )
        retriever.index([communities])

        filtered = retriever._prefilter_communities("价值投资策略", communities, level=0)

        assert len(filtered) == 2
        assert any(community.id == 2 for community in filtered)

    def test_negative_level_is_clamped_to_zero(self):
        communities = [Community(id=i, level=0, title=f"主题{i}", summary="一般内容") for i in range(3)]
        communities[2] = Community(id=99, level=0, title="投资策略", summary="价值投资")
        retriever = GraphGlobalRetriever(
            GraphGlobalConfig(community_level=0, prefilter_top_n=2),
            LLMConfig(api_key="sk-test"),
            llm=MockLLMClient(),
        )
        retriever.index([communities])

        filtered = retriever._prefilter_communities("价值投资策略", communities, level=-1)

        assert len(filtered) == 2
        assert any(community.id == 99 for community in filtered)

    def test_search_passes_requested_level_to_prefilter(self):
        level0 = [Community(id=i, level=0, title=f"主题{i}", summary="一般内容") for i in range(3)]
        level1 = [
            Community(id=10, level=1, title="主题A", summary="一般内容"),
            Community(id=11, level=1, title="主题B", summary="一般内容"),
            Community(id=12, level=1, title="投资策略", summary="价值投资"),
        ]
        llm = MockLLMClient(
            json_responses=[
                {"relevance": 0.9, "points": ["p"]},
                {"relevance": 0.9, "points": ["p"]},
            ],
            responses=["answer"],
        )
        retriever = GraphGlobalRetriever(
            GraphGlobalConfig(community_level=0, prefilter_top_n=2, relevance_threshold=0.2),
            LLMConfig(api_key="sk-test"),
            llm=llm,
        )
        retriever.index([level0, level1])

        retriever.search("价值投资策略", community_level=1)

        map_prompts = [prompt for _, prompt in llm.calls if "社区标题：" in prompt]
        assert any("投资策略" in prompt for prompt in map_prompts)


class TestRelevanceThreshold:
    def test_map_results_below_threshold_are_dropped(self):
        communities = [
            Community(id=0, level=0, title="A", summary="a"),
            Community(id=1, level=0, title="B", summary="b"),
        ]
        llm = MockLLMClient(
            json_responses=[
                {"relevance": 0.9, "points": ["keep"]},
                {"relevance": 0.4, "points": ["drop"]},
            ],
            responses=["final answer"],
        )
        retriever = GraphGlobalRetriever(
            GraphGlobalConfig(community_level=0, top_k=5, relevance_threshold=0.5),
            LLMConfig(api_key="sk-test"),
            llm=llm,
        )
        retriever.index([communities])

        answer = retriever.search("q")

        assert answer == "final answer"
        reduce_prompt = llm.calls[-1][1]
        assert "keep" in reduce_prompt
        assert "drop" not in reduce_prompt


class TestEmptyCommunities:
    def test_search_without_communities_returns_message(self):
        retriever = _retriever()

        assert "没有可用的社区摘要" in retriever.search("任何问题")
