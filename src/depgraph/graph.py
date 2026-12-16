"""Dependency graph construction and recursive depth-first traversal."""

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Callable

from depgraph.nuget import Dependency, NuGetClient


TEST_PACKAGE_PATTERN = re.compile(r"^[A-Z]+$")
MINIMUM_DEPTH = 0


class GraphError(ValueError):
    """Raised when a dependency graph cannot be created or parsed."""


@dataclass
class TraversalState:
    """Mutable state shared by recursive DFS helper functions."""

    provider: Callable[[str], list[str]]
    max_depth: int
    filter_text: str | None
    adjacency: dict[str, list[str]] = field(default_factory=dict)
    visited_depth: dict[str, int] = field(default_factory=dict)
    active: list[str] = field(default_factory=list)
    cycles: list[tuple[str, ...]] = field(default_factory=list)
    canonical_names: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class DependencyGraph:
    """A directed graph whose edges point from package to dependency."""

    root: str
    adjacency: dict[str, list[str]]
    cycles: list[tuple[str, ...]]

    @property
    def edge_count(self) -> int:
        """Return the number of directed dependency edges."""
        return sum(len(items) for items in self.adjacency.values())


def parse_test_graph(content: str) -> dict[str, list[str]]:
    """Parse an adjacency-list file containing uppercase package names."""
    graph: dict[str, list[str]] = {}
    for line_number, raw_line in enumerate(content.splitlines(), 1):
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        name, dependencies = _parse_graph_line(line, line_number)
        if name in graph:
            raise GraphError(f"duplicate package declaration: {name}")
        graph[name] = _unique_names(dependencies)
    if not graph:
        raise GraphError("test graph file contains no package declarations")
    _add_leaf_nodes(graph)
    return graph


def _parse_graph_line(line: str, line_number: int) -> tuple[str, list[str]]:
    """Validate one graph declaration and return its package and edges."""
    package, separator, raw_dependencies = line.partition(":")
    name = package.strip()
    valid_name = TEST_PACKAGE_PATTERN.fullmatch(name)
    if not separator or not valid_name:
        message = "invalid package declaration on line "
        raise GraphError(message + str(line_number))
    dependencies = raw_dependencies.split()
    invalid = any(
        not TEST_PACKAGE_PATTERN.fullmatch(item)
        for item in dependencies
    )
    if invalid:
        raise GraphError(f"invalid dependency on line {line_number}")
    return name, dependencies


def _add_leaf_nodes(graph: dict[str, list[str]]) -> None:
    """Add referenced packages that have no explicit dependency row."""
    dependencies = [name for items in graph.values() for name in items]
    for name in dependencies:
        graph.setdefault(name, [])


def load_test_graph(path: str) -> dict[str, list[str]]:
    """Read and parse a test graph from a UTF-8 text file."""
    try:
        content = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise GraphError(f"cannot read test graph: {error}") from error
    return parse_test_graph(content)


def build_graph(
    root: str,
    dependency_provider: Callable[[str], list[str]],
    max_depth: int = 0,
    filter_text: str | None = None,
) -> DependencyGraph:
    """Build a graph with recursive DFS, depth limits, and cycle tracking."""
    if max_depth < MINIMUM_DEPTH:
        raise GraphError("maximum depth cannot be negative")
    if _is_filtered(root, filter_text):
        raise GraphError("the root package is excluded by the filter")
    state = TraversalState(dependency_provider, max_depth, filter_text)
    state.canonical_names[root.casefold()] = root
    _visit(root, MINIMUM_DEPTH, state)
    return DependencyGraph(root, state.adjacency, state.cycles)


def _visit(package: str, depth: int, state: TraversalState) -> None:
    """Visit one package recursively and record its outgoing edges."""
    package_key = package.casefold()
    previous_depth = state.visited_depth.get(package_key)
    if previous_depth is not None and previous_depth <= depth:
        return
    state.visited_depth[package_key] = depth
    state.adjacency.setdefault(package, [])
    if state.max_depth and depth >= state.max_depth:
        return
    state.active.append(package)
    _visit_dependencies(package, depth, state)
    state.active.pop()


def _visit_dependencies(
    package: str,
    depth: int,
    state: TraversalState,
) -> None:
    """Process each outgoing dependency of the current package."""
    try:
        dependencies = state.provider(package)
    except Exception as error:
        message = f"cannot read dependencies of {package}: {error}"
        raise GraphError(message) from error
    for dependency in _unique_names(dependencies):
        if _is_filtered(dependency, state.filter_text):
            continue
        node_name = state.canonical_names.setdefault(
            dependency.casefold(), dependency
        )
        _add_edge(state.adjacency, package, node_name)
        state.adjacency.setdefault(node_name, [])
        active_names = {item.casefold() for item in state.active}
        if node_name.casefold() in active_names:
            _record_cycle(node_name, state.active, state.cycles)
            continue
        _visit(node_name, depth + 1, state)


def _add_edge(
    adjacency: dict[str, list[str]],
    package: str,
    dependency: str,
) -> None:
    """Append an edge unless it already exists case-insensitively."""
    existing = {item.casefold() for item in adjacency[package]}
    if dependency.casefold() not in existing:
        adjacency[package].append(dependency)


def _record_cycle(
    package: str,
    active: list[str],
    cycles: list[tuple[str, ...]],
) -> None:
    """Store a cycle path once, including its repeated start package."""
    start = next(
        index for index, name in enumerate(active)
        if name.casefold() == package.casefold()
    )
    cycle = tuple(active[start:] + [package])
    if cycle not in cycles:
        cycles.append(cycle)


def build_test_graph(
    root: str,
    graph_data: dict[str, list[str]],
    max_depth: int = 0,
    filter_text: str | None = None,
) -> DependencyGraph:
    """Build a test graph using the same DFS as the real NuGet mode."""
    if root not in graph_data:
        raise GraphError(f"root package is not present in test graph: {root}")
    return build_graph(
        root, lambda package: graph_data.get(package, []),
        max_depth, filter_text,
    )


def build_reverse_test_graph(
    root: str,
    graph_data: dict[str, list[str]],
    max_depth: int = 0,
    filter_text: str | None = None,
) -> DependencyGraph:
    """Build reverse dependencies from a complete test repository graph."""
    if root not in graph_data:
        raise GraphError(f"root package is not present in test graph: {root}")
    reverse_data = _invert_graph(graph_data)
    return build_graph(
        root, lambda package: reverse_data.get(package, []),
        max_depth, filter_text,
    )


def _invert_graph(
    graph_data: dict[str, list[str]],
) -> dict[str, list[str]]:
    """Reverse every directed edge in the supplied repository graph."""
    reverse_data = {name: [] for name in graph_data}
    for package, dependencies in graph_data.items():
        for dependency in dependencies:
            reverse_data.setdefault(dependency, []).append(package)
    return reverse_data


def build_nuget_graph(
    root: str,
    version: str,
    client: NuGetClient,
    max_depth: int = 0,
    filter_text: str | None = None,
) -> DependencyGraph:
    """Resolve NuGet dependency versions during recursive DFS traversal."""
    versions = {root.casefold(): version}

    def provide(package: str) -> list[str]:
        """Fetch one package manifest and resolve its child versions."""
        selected = versions[package.casefold()]
        dependencies = client.get_direct_dependencies(package, selected)
        return _resolve_child_versions(
            dependencies, versions, client, filter_text
        )

    return build_graph(root, provide, max_depth, filter_text)


def _resolve_child_versions(
    dependencies: list[Dependency],
    versions: dict[str, str],
    client: NuGetClient,
    filter_text: str | None,
) -> list[str]:
    """Select a version for each included dependency before its DFS visit."""
    result = []
    for dependency in dependencies:
        name = dependency.package_id
        if _is_filtered(name, filter_text):
            continue
        key = name.casefold()
        if key not in versions:
            versions[key] = client.resolve_version(
                name, dependency.version_range
            )
        result.append(name)
    return _unique_names(result)


def _is_filtered(package: str, filter_text: str | None) -> bool:
    """Return whether the package name contains the excluded substring."""
    return bool(filter_text and filter_text.casefold() in package.casefold())


def _unique_names(names: list[str]) -> list[str]:
    """Remove duplicate package names while preserving first occurrence."""
    result = []
    seen = set()
    for name in names:
        key = name.casefold()
        if key not in seen:
            seen.add(key)
            result.append(name)
    return result


def format_graph(graph: DependencyGraph) -> str:
    """Format the ordinary dependency graph for the CLI."""
    return _format_graph(graph, "Dependency graph")


def format_reverse_graph(graph: DependencyGraph) -> str:
    """Format the reverse dependency graph for the CLI."""
    return _format_graph(graph, "Reverse dependency graph")


def _format_graph(graph: DependencyGraph, title: str) -> str:
    """Format graph nodes, edges, counts, and detected cycles."""
    lines = [f"{title} for {graph.root}:"]
    for package, dependencies in graph.adjacency.items():
        lines.append(f"{package}:")
        if dependencies:
            lines.extend(f"  -> {name}" for name in dependencies)
        else:
            lines.append("  (no dependencies)")
    lines.append(
        f"Packages: {len(graph.adjacency)}; edges: {graph.edge_count}"
    )
    if graph.cycles:
        lines.append("Cycles detected:")
        for cycle in graph.cycles:
            lines.append("  " + " -> ".join(cycle))
    else:
        lines.append("Cycles: none")
    return "\n".join(lines)
