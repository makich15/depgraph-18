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
    build_test_graph,
    format_graph,
    load_test_graph,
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
    try:
        graph = _create_graph(settings)
    except (GraphError, NuGetError) as error:
        parser.error(str(error))
    print(format_graph(graph))
    return 0


def _create_graph(settings: Settings) -> DependencyGraph:
    """Select test or real NuGet graph construction from the settings."""
    if settings.test_mode:
        graph_data = load_test_graph(settings.repo)
        return build_test_graph(
            settings.package, graph_data, settings.max_depth,
            settings.filter_text,
        )
    if settings.version is None:
        raise NuGetError("--version is required in real NuGet mode")
    client = NuGetClient(settings.repo)
    return build_nuget_graph(
        settings.package, settings.version, client,
        settings.max_depth, settings.filter_text,
    )
