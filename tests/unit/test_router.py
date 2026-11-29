"""Unit tests for query router heuristic and LLM modes."""

from __future__ import annotations

import pytest

from src.config import LLMConfig
from src.retrieval.router import QueryRouter, QueryType
from tests.helpers import MockLLMClient


@pytest.fixture
def router():
    return QueryRouter(use_llm=False)


class TestQueryRouterHeuristic:
    def test_global_keywords_route_global(self, router):
        result = router.route("总结这篇文章的主要内容")
        assert result.query_type == QueryType.GLOBAL

    def test_what_is_question_routes_local(self, router):
        result = router.route("苹果是什么？")
        assert result.query_type == QueryType.LOCAL

    def test_specific_entity_question_routes_local(self, router):
        result = router.route("第三章提到了哪个公司？")
        assert result.query_type == QueryType.LOCAL

    def test_overview_question_routes_global(self, router):
        result = router.route("整体来看，核心观点是什么")
        assert result.query_type == QueryType.GLOBAL

    def test_english_summarize_routes_global(self, router):
        result = router.route("summarize the main themes")
        assert result.query_type == QueryType.GLOBAL

    def test_confidence_is_bounded(self, router):
        result = router.route("anything")
        assert 0.0 <= result.confidence <= 1.0


class TestQueryRouterLLM:
    def _router(self, response: str) -> QueryRouter:
        return QueryRouter(
            LLMConfig(api_key="sk-test"),
            use_llm=True,
            llm=MockLLMClient(responses=[response]),
        )

    def test_llm_global(self):
        result = self._router("GLOBAL").route("任意问题")
        assert result.query_type == QueryType.GLOBAL
        assert result.confidence == 0.9

    def test_llm_local(self):
        result = self._router("LOCAL").route("任意问题")
        assert result.query_type == QueryType.LOCAL
        assert result.confidence == 0.9

    def test_llm_failure_falls_back_to_heuristic(self):
        class _FailingLLM(MockLLMClient):
            def chat(self, system, user, temperature=None):
                raise RuntimeError("router unavailable")

        router = QueryRouter(LLMConfig(api_key="sk-test"), use_llm=True, llm=_FailingLLM())

        result = router.route("总结全文")

        assert result.query_type == QueryType.GLOBAL

    def test_use_llm_requires_client_or_config(self):
        with pytest.raises(ValueError, match="llm_config or llm"):
            QueryRouter(use_llm=True)
