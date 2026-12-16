"""Mermaid diagram generation for dependency graphs."""

from pathlib import Path

from depgraph.graph import DependencyGraph


class VisualizationError(ValueError):
    """Raised when a Mermaid diagram cannot be written."""


def format_mermaid(graph: DependencyGraph) -> str:
    """Return a Mermaid flowchart for every node and dependency edge."""
    names = list(graph.adjacency)
    node_ids = {name: f"node_{index}" for index, name in enumerate(names)}
    lines = ["flowchart TD"]
    lines.extend(_format_nodes(names, node_ids))
    lines.extend(_format_edges(graph, node_ids))
    return "\n".join(lines)


def _format_nodes(
    names: list[str],
    node_ids: dict[str, str],
) -> list[str]:
    """Create stable Mermaid node declarations with escaped labels."""
    return [
        f'    {node_ids[name]}["{_escape_label(name)}"]'
        for name in names
    ]


def _format_edges(
    graph: DependencyGraph,
    node_ids: dict[str, str],
) -> list[str]:
    """Create directed Mermaid edges in graph insertion order."""
    lines = []
    for package, dependencies in graph.adjacency.items():
        for dependency in dependencies:
            lines.append(
                f"    {node_ids[package]} --> {node_ids[dependency]}"
            )
    return lines


def _escape_label(value: str) -> str:
    """Escape characters that have special meaning in Mermaid labels."""
    return (
        value.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("|", "&#124;")
    )


def save_mermaid(graph: DependencyGraph, output_path: str) -> None:
    """Write the generated Mermaid diagram to a UTF-8 text file."""
    try:
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            format_mermaid(graph) + "\n",
            encoding="utf-8",
        )
    except OSError as error:
        message = f"cannot write Mermaid diagram: {error}"
        raise VisualizationError(message) from error
