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


def _layer(module: str) -> int | None:
    parts = module.split(".")
    if len(parts) < 2 or parts[0] != "src":
        return None
    return LAYERS.get(parts[1])


def _read_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
        elif isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
    return imports


def _internal_edges() -> dict[str, set[str]]:
    modules = {_module_name(path): path for path in SRC_ROOT.rglob("*.py")}
    edges: dict[str, set[str]] = {}
    for module, path in modules.items():
        edges[module] = {target for target in _read_imports(path) if target in modules}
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


class TestDependencyGraph:
    def test_no_import_cycles(self):
        cycles = _find_cycles(_internal_edges())
        assert cycles == [], "circular imports: " + "; ".join(" -> ".join(cycle) for cycle in cycles)

    def test_imports_only_point_downward(self):
        violations = []
        for source, targets in _internal_edges().items():
            if source in COMPOSITION_ROOTS:
                continue
            source_layer = _layer(source)
            for target in targets:
                target_layer = _layer(target)
                if source_layer is None or target_layer is None:
                    continue
                if target_layer > source_layer:
                    violations.append(f"{source} (L{source_layer}) -> {target} (L{target_layer})")
        assert violations == [], "layer violations: " + "; ".join(sorted(violations))

    def test_business_modules_do_not_import_composition_roots(self):
        importers = [source for source, targets in _internal_edges().items() if targets & COMPOSITION_ROOTS]
        assert importers == [], f"business modules import composition roots: {importers}"
