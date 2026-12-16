"""Command-line interface for dependency graph analysis."""

import argparse

from depgraph.config import (
    ConfigError,
    Settings,
    format_settings,
    make_settings,
)
from depgraph.graph import (
    DependencyGraph,
    GraphError,
    build_nuget_graph,
    build_reverse_test_graph,
    build_test_graph,
    format_graph,
    format_reverse_graph,
    load_test_graph,
)
from depgraph.visualization import (
    VisualizationError,
    format_mermaid,
    save_mermaid,
)
from depgraph.nuget import NuGetClient, NuGetError


def build_parser() -> argparse.ArgumentParser:
    """Create the parser and define all variant 18 options."""
    parser = argparse.ArgumentParser(
        prog="depgraph",
        description="NuGet dependency graph visualizer, variant 18",
    )
    parser.add_argument("--package", required=True, help="NuGet package ID")
    parser.add_argument("--repo", required=True, help="NuGet URL or test file")
    parser.add_argument("--test-mode", default="false")
    parser.add_argument("--version", default="")
    parser.add_argument("--max-depth", type=int, default=0)
    parser.add_argument("--filter", dest="filter_text", default="")
    parser.add_argument(
        "--reverse", action="store_true",
        help="show packages that depend on the selected package",
    )
    parser.add_argument(
        "--mermaid-output",
        default="",
        help="optional path for saving the Mermaid diagram",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse settings and display a dependency graph."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        settings = make_settings(
            args.package, args.repo, args.test_mode, args.version,
            args.max_depth, args.filter_text,
        )
    except ConfigError as error:
        parser.error(str(error))
    print(format_settings(settings))
    if args.reverse:
        print("operation=reverse-dependencies")
    try:
        graph = _create_graph(settings, args.reverse)
    except (GraphError, NuGetError) as error:
        parser.error(str(error))
    formatter = format_reverse_graph if args.reverse else format_graph
    print(formatter(graph))
    diagram = format_mermaid(graph)
    print("\nMermaid diagram:")
    print(diagram)
    if args.mermaid_output:
        try:
            save_mermaid(graph, args.mermaid_output)
        except VisualizationError as error:
            parser.error(str(error))
        print(f"Mermaid saved: {args.mermaid_output}")
    return 0


def _create_graph(
    settings: Settings,
    reverse: bool = False,
) -> DependencyGraph:
    """Select test or real NuGet graph construction from settings."""
    if settings.test_mode:
        graph_data = load_test_graph(settings.repo)
        builder = build_reverse_test_graph if reverse else build_test_graph
        return builder(
            settings.package, graph_data, settings.max_depth,
            settings.filter_text,
        )
    if reverse:
        message = (
            "--reverse currently requires --test-mode true: "
            "NuGet V3 does not expose a reverse-dependency index"
        )
        raise GraphError(message)
    if settings.version is None:
        raise NuGetError("--version is required in real NuGet mode")
    client = NuGetClient(settings.repo)
    return build_nuget_graph(
        settings.package, settings.version, client,
        settings.max_depth, settings.filter_text,
    )
