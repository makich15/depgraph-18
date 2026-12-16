"""Tests for Mermaid dependency graph visualization."""

from contextlib import redirect_stdout
from io import StringIO
import tempfile
import unittest
from pathlib import Path

from depgraph.cli import main
from depgraph.graph import build_graph
from depgraph.visualization import (
    VisualizationError,
    format_mermaid,
    save_mermaid,
)


class TestMermaidFormatting(unittest.TestCase):
    """Check Mermaid nodes, edges, cycles, and labels."""

    def test_nodes_and_edges_are_rendered(self):
        """Every package and directed dependency is included."""
        data = {"A": ["B", "C"], "B": ["D"], "C": [], "D": []}
        diagram = format_mermaid(build_graph("A", data.get))
        self.assertIn('node_0["A"]', diagram)
        self.assertIn('node_1["B"]', diagram)
        self.assertIn("node_0 --> node_1", diagram)
        self.assertIn("node_1 --> node_2", diagram)

    def test_shared_dependency_has_one_node(self):
        """A shared dependency is declared once and has two incoming edges."""
        data = {"A": ["B", "C"], "B": ["D"], "C": ["D"], "D": []}
        diagram = format_mermaid(build_graph("A", data.get))
        self.assertEqual(diagram.count('["D"]'), 1)
        self.assertEqual(diagram.count("--> node_2"), 2)

    def test_cycles_are_rendered_as_edges(self):
        """A back edge remains visible in the Mermaid flowchart."""
        data = {"A": ["B"], "B": ["A"]}
        diagram = format_mermaid(build_graph("A", data.get))
        self.assertIn("node_1 --> node_0", diagram)

    def test_special_label_characters_are_escaped(self):
        """Labels do not break Mermaid's quoted node syntax."""
        data = {"A&B": ['X"Y'], 'X"Y': []}
        diagram = format_mermaid(build_graph("A&B", data.get))
        self.assertIn("A&amp;B", diagram)
        self.assertIn("X&quot;Y", diagram)

    def test_diagram_starts_with_flowchart_declaration(self):
        """Mermaid output declares a top-down flowchart."""
        diagram = format_mermaid(build_graph("A", lambda name: []))
        self.assertTrue(diagram.startswith("flowchart TD"))


class TestMermaidOutput(unittest.TestCase):
    """Check saving diagrams and using the optional CLI output path."""

    def test_save_mermaid(self):
        """The diagram is saved as UTF-8 text with a final newline."""
        graph = build_graph("A", lambda name: ["B"] if name == "A" else [])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "graph.mmd"
            save_mermaid(graph, str(path))
            content = path.read_text(encoding="utf-8")
        self.assertIn("flowchart TD", content)
        self.assertTrue(content.endswith("\n"))

    def test_save_failure_is_reported(self):
        """An invalid output path raises a readable visualization error."""
        graph = build_graph("A", lambda name: [])
        with tempfile.TemporaryDirectory() as folder:
            blocker = Path(folder) / "occupied"
            blocker.write_text("file", encoding="utf-8")
            path = blocker / "graph.mmd"
            with self.assertRaises(VisualizationError):
                save_mermaid(graph, str(path))

    def test_cli_prints_mermaid(self):
        """The CLI displays Mermaid text after the graph summary."""
        with tempfile.TemporaryDirectory() as folder:
            graph_path = Path(folder) / "graph.txt"
            graph_path.write_text("A: B\nB:\n", encoding="utf-8")
            output = StringIO()
            arguments = [
                "--package", "A", "--repo", str(graph_path),
                "--test-mode", "true",
            ]
            with redirect_stdout(output):
                result = main(arguments)
        self.assertEqual(result, 0)
        self.assertIn("Mermaid diagram:", output.getvalue())
        self.assertIn("flowchart TD", output.getvalue())

    def test_cli_saves_requested_diagram(self):
        """The optional CLI argument stores the Mermaid source file."""
        with tempfile.TemporaryDirectory() as folder:
            graph_path = Path(folder) / "graph.txt"
            output_path = Path(folder) / "result.mmd"
            graph_path.write_text("A: B\nB:\n", encoding="utf-8")
            arguments = [
                "--package", "A", "--repo", str(graph_path),
                "--test-mode", "true", "--mermaid-output",
                str(output_path),
            ]
            with redirect_stdout(StringIO()):
                result = main(arguments)
            content = output_path.read_text(encoding="utf-8")
        self.assertEqual(result, 0)
        self.assertIn("node_0 --> node_1", content)


if __name__ == "__main__":
    unittest.main()
