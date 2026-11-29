"""Unit tests for the canonical community schema and detector config."""

from __future__ import annotations

import json

import networkx as nx

from src.graph.community import (
    Community,
    CommunityDetector,
    load_community_hierarchy,
    save_community_hierarchy,
)


class TestCommunitySerialization:
    def test_roundtrip_preserves_all_fields(self, tmp_path):
        hierarchy = [
            [
                Community(
                    id=0,
                    level=0,
                    node_keys=["apple", "google"],
                    title="Tech",
                    summary="Companies",
                    key_findings=["f1"],
                    importance_score=0.8,
                )
            ],
            [Community(id=1, level=1, node_keys=["apple"])],
        ]
        path = tmp_path / "communities.json"
        save_community_hierarchy(hierarchy, path)

        loaded = load_community_hierarchy(path)
        assert [[c.to_dict() for c in level] for level in loaded] == [
            [c.to_dict() for c in level] for level in hierarchy
        ]

    def test_from_dict_applies_defaults(self):
        community = Community.from_dict({"id": 3, "level": 1})
        assert community.node_keys == []
        assert community.title == ""
        assert community.summary == ""
        assert community.key_findings == []
        assert community.importance_score == 0.0

    def test_save_creates_parent_directory(self, tmp_path):
        path = tmp_path / "nested" / "communities.json"
        save_community_hierarchy([], path)
        assert json.loads(path.read_text(encoding="utf-8")) == []


class TestCommunityDetectorConfig:
    def test_hierarchy_follows_configured_resolutions(self):
        graph = nx.Graph()
        graph.add_edges_from([(0, 1), (1, 2), (2, 0), (3, 4), (4, 5), (5, 3)])

        detector = CommunityDetector(max_levels=2, resolutions=[0.5, 1.0, 2.0])
        hierarchy = detector.detect(graph)

        assert len(hierarchy) == 2
        assert [level[0].level for level in hierarchy] == [0, 1]

    def test_configured_resolutions_are_passed_to_leiden(self, monkeypatch):
        seen: list[float] = []

        def fake_leiden(self, objective_function, resolution):
            seen.append(resolution)
            return [[0, 1, 2], [3, 4, 5]]

        monkeypatch.setattr("igraph.Graph.community_leiden", fake_leiden)
        graph = nx.Graph()
        graph.add_edges_from([(0, 1), (1, 2), (2, 0), (3, 4), (4, 5), (5, 3)])

        detector = CommunityDetector(max_levels=3, resolutions=[0.25, 1.5, 3.0, 9.0])
        hierarchy = detector.detect(graph)

        assert seen == [0.25, 1.5, 3.0]
        assert len(hierarchy) == 3

    def test_empty_resolutions_are_not_replaced_by_defaults(self):
        graph = nx.Graph()
        graph.add_edge(0, 1)

        detector = CommunityDetector(resolutions=[])

        assert detector.resolutions == []
        assert detector.detect(graph) == []

    def test_empty_graph_returns_no_levels(self):
        assert CommunityDetector().detect(nx.Graph()) == []
