"""Unit tests for ExpertAgent turn bookkeeping and answer assembly."""

from __future__ import annotations

from src.agent.agent import ExpertAgent, Message
from src.document.chunker import Chunk
from src.retrieval.hybrid import RetrievalResult
from src.retrieval.router import QueryType
from tests.helpers import MockLLMClient


class FakeRetriever:
    def __init__(self, results: list[RetrievalResult]):
        self._results = list(results)
        self.queries: list[str] = []
        self.search_use_dense: list[bool] = []
        self.indexed = False
        self.indexed_use_dense: bool | None = None

    def search(self, query: str, use_dense: bool = False) -> RetrievalResult:
        self.queries.append(query)
        self.search_use_dense.append(use_dense)
        return self._results.pop(0)

    def index_from_files(self, *args, use_dense: bool = False, **kwargs) -> None:
        self.indexed = True
        self.indexed_use_dense = use_dense


def _local_result(score: float = 0.9) -> RetrievalResult:
    chunk = Chunk(content="chunk content", metadata={"source": "doc"}, chunk_index=0)
    return RetrievalResult(
        query="q",
        query_type=QueryType.LOCAL,
        routing_confidence=0.4,
        chunks=[(chunk, score, "bm25")],
    )


def _global_result(answer: str = "global answer") -> RetrievalResult:
    return RetrievalResult(
        query="q",
        query_type=QueryType.GLOBAL,
        routing_confidence=0.9,
        chunks=[],
        global_answer=answer,
    )


def _agent(settings_no_validate, results: list[RetrievalResult], responses: list[str] | None = None):
    llm = MockLLMClient(responses=responses)
    retriever = FakeRetriever(results)
    return ExpertAgent(settings_no_validate, llm=llm, retriever=retriever), llm, retriever


class TestChat:
    def test_local_answer_is_recorded_with_metadata(self, settings_no_validate):
        agent, llm, _ = _agent(settings_no_validate, [_local_result()], ["local answer"])

        answer = agent.chat("question")

        assert answer.startswith("local answer")
        assert "📎 检索方式: bm25 | 类型: local" in answer
        assert [message.role for message in agent.history] == ["user", "assistant"]
        assert agent.history[1].metadata == {"query_type": "local", "routing_confidence": 0.4}
        assert len(llm.calls) == 1

    def test_global_answer_bypasses_generation_llm(self, settings_no_validate):
        agent, llm, _ = _agent(settings_no_validate, [_global_result("map-reduce answer")])

        answer = agent.chat("question")

        assert answer.startswith("map-reduce answer")
        assert "graph_global" in answer
        assert "类型: global" in answer
        assert agent.history[-1].metadata == {"query_type": "global", "routing_confidence": 0.9}
        assert llm.calls == []

    def test_history_is_trimmed_to_max_rounds(self, settings_no_validate):
        results = [_local_result() for _ in range(11)]
        responses = [f"answer-{i}" for i in range(11)]
        agent, _, _ = _agent(settings_no_validate, results, responses)

        for i in range(11):
            agent.chat(f"question-{i}")

        assert len(agent.history) == agent.max_history * 2
        assert agent.history[0] == Message(role="user", content="question-1")

    def test_reset_clears_history(self, settings_no_validate):
        agent, _, _ = _agent(settings_no_validate, [_local_result()], ["answer"])
        agent.chat("question")

        agent.reset()

        assert agent.history == []


class TestChatStream:
    def test_stream_records_full_answer_and_source_note(self, settings_no_validate):
        agent, _, _ = _agent(settings_no_validate, [_local_result()], ["streamed"])

        tokens = list(agent.chat_stream("question"))

        full = "".join(tokens)
        assert full.startswith("streamed")
        assert "📎 检索方式: bm25 | 类型: local" in full
        assert agent.history[-1].content == full
        assert agent.history[-1].metadata["query_type"] == "local"

    def test_global_stream_yields_precomputed_answer(self, settings_no_validate):
        agent, llm, _ = _agent(settings_no_validate, [_global_result("global stream")])

        full = "".join(agent.chat_stream("question"))

        assert full.startswith("global stream")
        assert "类型: global" in full
        assert llm.calls == []


class TestInitialize:
    def test_delegates_to_retriever(self, settings_no_validate):
        agent, _, retriever = _agent(settings_no_validate, [])
        agent.initialize()

        assert retriever.indexed is True


class TestExternalHistory:
    def test_chat_uses_external_history_without_touching_agent_history(self, settings_no_validate):
        agent, _, _ = _agent(settings_no_validate, [_local_result()], ["answer"])
        external = [Message(role="user", content="prior")]

        answer = agent.chat("question", history=external)

        assert [message.content for message in external] == ["prior", "question", answer]
        assert agent.history == []

    def test_chat_stream_uses_external_history(self, settings_no_validate):
        agent, _, _ = _agent(settings_no_validate, [_local_result()], ["streamed"])
        external: list[Message] = []

        full = "".join(agent.chat_stream("question", history=external))

        assert external[-1] == Message(
            role="assistant",
            content=full,
            metadata={"query_type": "local", "routing_confidence": 0.4},
        )
        assert agent.history == []

    def test_trimming_applies_to_external_history(self, settings_no_validate):
        results = [_local_result() for _ in range(11)]
        responses = [f"answer-{i}" for i in range(11)]
        agent, _, _ = _agent(settings_no_validate, results, responses)
        external: list[Message] = []

        for i in range(11):
            agent.chat(f"question-{i}", history=external)

        assert len(external) == agent.max_history * 2
        assert external[0] == Message(role="user", content="question-1")
        assert agent.history == []

    def test_reset_can_target_external_history(self, settings_no_validate):
        agent, _, _ = _agent(settings_no_validate, [_local_result()], ["answer"])
        external = [Message(role="user", content="prior")]
        agent.chat("question", history=external)

        agent.reset(history=external)

        assert external == []
        assert agent.history == []


class TestDenseSelection:
    def test_dense_enabled_from_config_is_passed_to_search(self, settings_no_validate):
        settings_no_validate.retrieval.dense.enabled = True
        agent, _, retriever = _agent(settings_no_validate, [_local_result()], ["answer"])

        agent.chat("question")

        assert retriever.search_use_dense[-1] is True

    def test_initialize_uses_config_dense_flag(self, settings_no_validate):
        settings_no_validate.retrieval.dense.enabled = True
        agent, _, retriever = _agent(settings_no_validate, [])

        agent.initialize()

        assert retriever.indexed_use_dense is True

    def test_initialize_explicit_flag_overrides_config(self, settings_no_validate):
        settings_no_validate.retrieval.dense.enabled = True
        agent, _, retriever = _agent(settings_no_validate, [])

        agent.initialize(use_dense=False)

        assert retriever.indexed_use_dense is False
