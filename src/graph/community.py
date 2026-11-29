from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

import igraph as ig
import networkx as nx

from src.config import DEFAULT_GRAPH_RESOLUTIONS

logger = logging.getLogger(__name__)


@dataclass
class Community:
    id: int
    level: int
    node_keys: list[str] = field(default_factory=list)
    summary: str = ""
    title: str = ""
    key_findings: list[str] = field(default_factory=list)
    importance_score: float = 0.0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "level": self.level,
            "node_keys": self.node_keys,
            "title": self.title,
            "summary": self.summary,
            "key_findings": self.key_findings,
            "importance_score": self.importance_score,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Community:
        return cls(
            id=data["id"],
            level=data["level"],
            node_keys=list(data.get("node_keys", [])),
            title=data.get("title", ""),
            summary=data.get("summary", ""),
            key_findings=list(data.get("key_findings", [])),
            importance_score=float(data.get("importance_score", 0.0)),
        )


def save_community_hierarchy(hierarchy: list[list[Community]], path: str | Path) -> None:
    """Write a list-of-levels community hierarchy using the canonical schema."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = [[community.to_dict() for community in level] for level in hierarchy]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_community_hierarchy(path: str | Path) -> list[list[Community]]:
    """Read a list-of-levels community hierarchy."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return [[Community.from_dict(item) for item in level] for level in raw]


class CommunityDetector:
    def __init__(
        self,
        algorithm: str = "leiden",
        max_levels: int = 3,
        resolutions: list[float] | None = None,
    ):
        self.algorithm = algorithm
        self.max_levels = max_levels
        self.resolutions = list(DEFAULT_GRAPH_RESOLUTIONS) if resolutions is None else list(resolutions)

    def detect(self, graph: nx.Graph, resolutions: list[float] | None = None) -> list[list[Community]]:
        if graph.number_of_nodes() == 0:
            return []

        if resolutions is None:
            resolutions = self.resolutions

        ig_graph, node_mapping = self._nx_to_igraph(graph)
        reverse_mapping = {v: k for k, v in node_mapping.items()}

        hierarchy: list[list[Community]] = []

        for level, resolution in enumerate(resolutions[: self.max_levels]):
            if self.algorithm == "leiden":
                partition = ig_graph.community_leiden(
                    objective_function="modularity",
                    resolution=resolution,
                )
            else:
                partition = ig_graph.community_multilevel(resolution=resolution)

            communities = self._partition_to_communities(partition, reverse_mapping, level)
            if communities:
                hierarchy.append(communities)
                logger.info(f"Level {level} (resolution={resolution:.2f}): {len(communities)} communities")

        return hierarchy

    def _nx_to_igraph(self, graph: nx.Graph) -> tuple[ig.Graph, dict[str, int]]:
        node_list = list(graph.nodes())
        node_mapping = {node: i for i, node in enumerate(node_list)}

        ig_graph = ig.Graph(n=len(node_list), directed=False)

        edges = []
        weights = []
        for u, v, data in graph.edges(data=True):
            edges.append((node_mapping[u], node_mapping[v]))
            weights.append(data.get("weight", 1.0))

        ig_graph.add_edges(edges)
        ig_graph.es["weight"] = weights

        return ig_graph, node_mapping

    def _partition_to_communities(
        self,
        partition: ig.VertexClustering,
        reverse_mapping: dict[int, str],
        level: int,
    ) -> list[Community]:
        communities = []
        for comm_id, members in enumerate(partition):
            if not members:
                continue
            node_keys = [reverse_mapping[m] for m in members]
            communities.append(Community(id=comm_id, level=level, node_keys=node_keys))
        return communities
