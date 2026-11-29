"""Enforce the dependency rules recorded in ADR-0001 / ADR-0006."""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOT = REPO_ROOT / "src"

# Lower layers may be imported by higher layers, never the other way around.
LAYERS = {
    "config": 0,
    "utils": 0,
    "document": 1,
    "extraction": 2,
    "graph": 3,
    "retrieval": 4,
    "agent": 5,
}
COMPOSITION_ROOTS = {"src.main"}


def _module_name(path: Path) -> str:
    parts = list(path.relative_to(REPO_ROOT).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _is_package(path: Path) -> bool:
    return path.name == "__init__.py"


def _layer(module: str) -> int | None:
    parts = module.split(".")
    if len(parts) < 2 or parts[0] != "src":
        return None
    return LAYERS.get(parts[1])


def _import_base(current_module: str, is_package: bool, node: ast.ImportFrom) -> str:
    if not node.level:
        return node.module or ""
    base = current_module if is_package else current_module.rpartition(".")[0]
    for _ in range(node.level - 1):
        base = base.rpartition(".")[0]
    if node.module:
        base = f"{base}.{node.module}" if base else node.module
    return base


def _import_targets(source: str, current_module: str, is_package: bool, known: set[str]) -> set[str]:
    """Resolve absolute, package-level, and relative imports to known module names."""
    tree = ast.parse(source)
    targets: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in known:
                    targets.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            base = _import_base(current_module, is_package, node)
            if base in known:
                targets.add(base)
            for alias in node.names:
                candidate = f"{base}.{alias.name}" if base else alias.name
                if candidate in known:
                    targets.add(candidate)
    return targets


def _internal_edges() -> dict[str, set[str]]:
    modules = {_module_name(path): path for path in SRC_ROOT.rglob("*.py")}
    known = set(modules)
    edges: dict[str, set[str]] = {}
    for module, path in modules.items():
        edges[module] = _import_targets(
            path.read_text(encoding="utf-8"),
            module,
            _is_package(path),
            known,
        )
    return edges


def _find_cycles(edges: dict[str, set[str]]) -> list[list[str]]:
    cycles: list[list[str]] = []
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(module: str) -> None:
        state[module] = 1
        stack.append(module)
        for target in edges.get(module, ()):
            if state.get(target, 0) == 0:
                visit(target)
            elif state[target] == 1:
                cycles.append(stack[stack.index(target) :] + [target])
        stack.pop()
        state[module] = 2

    for module in sorted(edges):
        if state.get(module, 0) == 0:
            visit(module)
    return cycles


def _layer_violations(edges: dict[str, set[str]]) -> list[str]:
    violations = []
    for source, targets in edges.items():
        if source in COMPOSITION_ROOTS:
            continue
        source_layer = _layer(source)
        for target in targets:
            target_layer = _layer(target)
            if source_layer is None or target_layer is None:
                continue
            if target_layer > source_layer:
                violations.append(f"{source} (L{source_layer}) -> {target} (L{target_layer})")
    return violations


class TestDependencyGraph:
    def test_no_import_cycles(self):
        cycles = _find_cycles(_internal_edges())
        assert cycles == [], "circular imports: " + "; ".join(" -> ".join(cycle) for cycle in cycles)

    def test_imports_only_point_downward(self):
        violations = _layer_violations(_internal_edges())
        assert violations == [], "layer violations: " + "; ".join(sorted(violations))

    def test_business_modules_do_not_import_composition_roots(self):
        importers = [source for source, targets in _internal_edges().items() if targets & COMPOSITION_ROOTS]
        assert importers == [], f"business modules import composition roots: {importers}"

    def test_scanner_sees_a_non_trivial_graph(self):
        """Guard against a vacuous pass if import discovery degrades."""
        edges = _internal_edges()
        assert len(edges) >= 20
        assert sum(len(targets) for targets in edges.values()) >= 30


class TestScannerCanaries:
    def test_resolves_absolute_package_and_module_imports(self):
        source = """
import src.graph.builder
from src import main
from src.graph import builder
from src.retrieval import tokenize
"""
        known = {
            "src",
            "src.main",
            "src.graph",
            "src.graph.builder",
            "src.retrieval",
            "src.retrieval.tokenize",
        }
        assert _import_targets(source, "src.document.chunker", False, known) == known

    def test_resolves_relative_imports(self):
        source = """
from . import sibling
from .loader import Document
from ..retrieval import tokenize
"""
        known = {
            "src.document",
            "src.document.sibling",
            "src.document.loader",
            "src.retrieval",
            "src.retrieval.tokenize",
        }
        expected = {
            "src.document",
            "src.document.sibling",
            "src.document.loader",
            "src.retrieval",
            "src.retrieval.tokenize",
        }
        assert _import_targets(source, "src.document.chunker", False, known) == expected

    def test_resolves_relative_imports_from_package_init(self):
        source = "from . import loader\nfrom .chunker import Chunk"
        known = {"src.document.loader", "src.document.chunker"}
        assert _import_targets(source, "src.document", True, known) == known

    def test_detects_synthetic_layer_violation(self):
        edges = {"src.config": {"src.retrieval.hybrid"}}
        assert _layer_violations(edges) == ["src.config (L0) -> src.retrieval.hybrid (L4)"]

    def test_detects_synthetic_cycle(self):
        cycles = _find_cycles({"src.document.a": {"src.document.b"}, "src.document.b": {"src.document.a"}})
        assert cycles != []
