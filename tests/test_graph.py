"""Tests for recursive graph traversal and test repository support."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import tempfile
import unittest
from pathlib import Path

from depgraph.cli import main
from depgraph.graph import (
    GraphError,
    build_graph,
    build_nuget_graph,
    build_reverse_test_graph,
    build_test_graph,
    format_graph,
    format_reverse_graph,
    load_test_graph,
    parse_test_graph,
)
from depgraph.nuget import Dependency


SIMPLE_GRAPH = {
    "A": ["B", "C"],
    "B": ["D"],
    "C": ["D", "E"],
    "D": [],
    "E": [],
}


class TestGraphFileParsing(unittest.TestCase):
    """Check the uppercase adjacency-list test repository format."""

    def test_parse_graph_and_add_leaf_nodes(self):
        """Referenced packages are added even without declarations."""
        parsed = parse_test_graph("A: B C\nB: D\n")
        self.assertEqual(parsed["A"], ["B", "C"])
        self.assertEqual(parsed["B"], ["D"])
        self.assertEqual(parsed["D"], [])

    def test_comments_and_empty_lines(self):
        """Comments and blank lines are ignored by the parser."""
        parsed = parse_test_graph("# sample\n\nA: B # edge\nB:\n")
        self.assertEqual(parsed, {"A": ["B"], "B": []})

    def test_invalid_declaration(self):
        """Malformed package declarations are rejected."""
        with self.assertRaises(GraphError):
            parse_test_graph("lowercase: B\n")

    def test_invalid_dependency(self):
        """Dependencies must be uppercase Latin package names."""
        with self.assertRaises(GraphError):
            parse_test_graph("A: bad-name\n")

    def test_duplicate_declaration(self):
        """A package may be declared only once."""
        with self.assertRaises(GraphError):
            parse_test_graph("A: B\nA: C\n")

    def test_load_graph_file(self):
        """A UTF-8 test graph can be loaded from a real file."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "graph.txt"
            path.write_text("A: B\nB:\n", encoding="utf-8")
            self.assertEqual(load_test_graph(str(path))["A"], ["B"])

    def test_empty_graph(self):
        """An empty file is not a valid test repository."""
        with self.assertRaises(GraphError):
            parse_test_graph("# no packages\n")


class TestDepthFirstTraversal(unittest.TestCase):
    """Check transitive DFS, depth limits, filters, and cycle handling."""

    def setUp(self):
        """Prepare a provider backed by the common test graph."""
        self.provider = lambda package: SIMPLE_GRAPH.get(package, [])

    def test_transitive_dfs(self):
        """DFS visits direct and transitive dependencies once."""
        result = build_graph("A", self.provider)
        self.assertEqual(
            result.adjacency,
            {
                "A": ["B", "C"],
                "B": ["D"],
                "D": [],
                "C": ["D", "E"],
                "E": [],
            },
        )
        self.assertEqual(result.edge_count, 5)

    def test_maximum_depth(self):
        """A depth of one includes direct dependencies only."""
        result = build_graph("A", self.provider, max_depth=1)
        self.assertEqual(result.adjacency, {"A": ["B", "C"], "B": [], "C": []})

    def test_zero_depth_means_unlimited(self):
        """A zero depth limit allows the complete graph traversal."""
        result = build_graph("A", self.provider, max_depth=0)
        self.assertEqual(len(result.adjacency), 5)

    def test_filter_excludes_matching_packages(self):
        """Packages containing the filter text are not traversed or linked."""
        result = build_graph("A", self.provider, filter_text="c")
        self.assertEqual(result.adjacency["A"], ["B"])
        self.assertNotIn("C", result.adjacency)

    def test_root_cannot_be_filtered(self):
        """Filtering out the selected root produces a clear graph error."""
        with self.assertRaises(GraphError):
            build_graph("A", self.provider, filter_text="a")

    def test_negative_depth_is_rejected(self):
        """Negative depths are rejected even outside CLI validation."""
        with self.assertRaises(GraphError):
            build_graph("A", self.provider, max_depth=-1)

    def test_cycle_is_detected(self):
        """A back edge is recorded as a cycle without infinite recursion."""
        cycle_data = {"A": ["B"], "B": ["C"], "C": ["A"]}
        result = build_graph("A", cycle_data.get)
        self.assertEqual(result.cycles, [("A", "B", "C", "A")])

    def test_diamond_graph_does_not_duplicate_nodes(self):
        """A shared dependency is represented once in the node mapping."""
        result = build_graph("A", self.provider)
        self.assertEqual(list(result.adjacency).count("D"), 1)


    def test_package_names_are_case_insensitive(self):
        """Different ID casing does not create duplicate graph nodes."""
        data = {"Root": ["Child"], "Child": ["root"]}
        result = build_graph("Root", data.get)
        self.assertEqual(len(result.adjacency), 2)
        self.assertEqual(result.cycles, [("Root", "Child", "Root")])

    def test_test_graph_requires_existing_root(self):
        """The selected test package must be declared or referenced."""
        with self.assertRaises(GraphError):
            build_test_graph("Z", SIMPLE_GRAPH)

    def test_graph_format_includes_counts(self):
        """The CLI graph text includes package and edge counts."""
        result = build_graph("A", self.provider)
        output = format_graph(result)
        self.assertIn("Packages: 5; edges: 5", output)
        self.assertIn("Cycles: none", output)

    def test_format_reports_cycles(self):
        """Detected cycles are included in readable graph output."""
        data = {"A": ["B"], "B": ["A"]}
        output = format_graph(build_graph("A", data.get))
        self.assertIn("A -> B -> A", output)

    def test_cli_builds_test_graph(self):
        """CLI test mode prints the graph loaded from the chosen file."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "graph.txt"
            path.write_text("A: B\nB:\n", encoding="utf-8")
            output = StringIO()
            arguments = [
                "--package", "A", "--repo", str(path),
                "--test-mode", "true", "--max-depth", "0",
            ]
            with redirect_stdout(output):
                result = main(arguments)
        self.assertEqual(result, 0)
        self.assertIn("Dependency graph for A", output.getvalue())
        self.assertIn("A:\n  -> B", output.getvalue())


class TestReverseDependencies(unittest.TestCase):
    """Check direct and transitive reverse dependency traversal."""

    def test_direct_and_transitive_reverse_dependencies(self):
        """A package maps to packages that depend on it, recursively."""
        result = build_reverse_test_graph("D", SIMPLE_GRAPH)
        self.assertEqual(result.adjacency["D"], ["B", "C"])
        self.assertEqual(result.adjacency["B"], ["A"])
        self.assertEqual(result.adjacency["C"], ["A"])
        self.assertEqual(result.edge_count, 4)

    def test_reverse_depth_limit(self):
        """A depth of one returns direct dependents only."""
        result = build_reverse_test_graph("D", SIMPLE_GRAPH, max_depth=1)
        self.assertEqual(
            result.adjacency,
            {"D": ["B", "C"], "B": [], "C": []},
        )

    def test_reverse_filter(self):
        """The package filter excludes matching reverse dependents."""
        result = build_reverse_test_graph(
            "D", SIMPLE_GRAPH, filter_text="b"
        )
        self.assertEqual(result.adjacency["D"], ["C"])
        self.assertNotIn("B", result.adjacency)

    def test_reverse_cycles_are_detected(self):
        """The shared DFS cycle handling also applies to reversed edges."""
        graph_data = {"A": ["B"], "B": ["C"], "C": ["A"]}
        result = build_reverse_test_graph("A", graph_data)
        self.assertEqual(result.cycles, [("A", "C", "B", "A")])

    def test_reverse_root_must_exist(self):
        """A missing package is rejected instead of returning an empty graph."""
        with self.assertRaises(GraphError):
            build_reverse_test_graph("Z", SIMPLE_GRAPH)

    def test_reverse_formatter_has_clear_heading(self):
        """Reverse results have a distinct heading in the CLI output."""
        result = build_reverse_test_graph("D", SIMPLE_GRAPH)
        output = format_reverse_graph(result)
        self.assertIn("Reverse dependency graph for D", output)
        self.assertIn("D:\n  -> B", output)

    def test_cli_reverse_mode(self):
        """The --reverse option selects the reversed test repository."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "graph.txt"
            path.write_text("A: B\nB: D\nD:\n", encoding="utf-8")
            output = StringIO()
            arguments = [
                "--package", "D", "--repo", str(path),
                "--test-mode", "true", "--reverse",
            ]
            with redirect_stdout(output):
                result = main(arguments)
        self.assertEqual(result, 0)
        self.assertIn("Reverse dependency graph for D", output.getvalue())
        self.assertIn("D:\n  -> B", output.getvalue())
        self.assertIn("operation=reverse-dependencies", output.getvalue())


    def test_real_nuget_reverse_mode_is_rejected(self):
        """Real feeds are rejected because NuGet has no reverse index."""
        arguments = [
            "--package", "Newtonsoft.Json",
            "--repo", "https://api.nuget.org/v3/index.json",
            "--test-mode", "false", "--version", "13.0.3",
            "--reverse",
        ]
        with redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit) as result:
                main(arguments)
        self.assertEqual(result.exception.code, 2)


class TestRealGraphVersionResolution(unittest.TestCase):
    """Check graph building with versioned NuGet dependency records."""

    def test_nuget_builder_uses_selected_versions(self):
        """NuGet graph traversal passes resolved versions to the client."""
        class FakeClient:
            """Provide deterministic NuGet lookups for this test."""

            def __init__(self):
                """Store dependency lookup calls for assertions."""
                self.requests = []

            def get_direct_dependencies(self, package, version):
                """Return a root dependency and record package versions."""
                self.requests.append((package, version))
                if package == "Root":
                    return [Dependency("Child", "[1.0,2.0)", "any")]
                return []

            def resolve_version(self, package, version_range):
                """Resolve every child dependency to a predictable version."""
                self.assertion = (package, version_range)
                return "1.5.0"

        client = FakeClient()
        result = build_nuget_graph("Root", "3.0.0", client)
        self.assertEqual(result.adjacency["Root"], ["Child"])
        expected = [("Root", "3.0.0"), ("Child", "1.5.0")]
        self.assertEqual(client.requests, expected)



if __name__ == "__main__":
    unittest.main()
