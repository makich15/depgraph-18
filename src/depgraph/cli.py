"""Command-line interface for dependency graph analysis."""

import argparse

from depgraph.config import ConfigError, format_settings, make_settings
from depgraph.nuget import NuGetClient, NuGetError, format_dependencies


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
    """Parse settings, report validation errors, and print configuration."""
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
    if settings.test_mode:
        parser.error(
            "NuGet lookup requires --test-mode false; "
            "test graph support is added in stage 3"
        )
    if settings.version is None:
        parser.error("--version is required for NuGet dependency lookup")
    try:
        client = NuGetClient(settings.repo)
        dependencies = client.get_direct_dependencies(
            settings.package, settings.version
        )
    except NuGetError as error:
        parser.error(str(error))
    print(format_dependencies(dependencies))
    return 0
