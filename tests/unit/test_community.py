"""Unit tests for the canonical community hierarchy schema."""

from __future__ import annotations

import json

from src.graph.community import Community, load_community_hierarchy, save_community_hierarchy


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
