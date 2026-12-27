"""Check public graph commands, report shapes and safe diagram export."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from nexus.graph.config import GraphConfig
from nexus.graph.directed_graph import DirectedGraph
from nexus.graph.exporter import diagram, select_export
from nexus.models.graph import GraphNode

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "graph_sample"


class GraphCliTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "nexus", *map(str, args)], capture_output=True, encoding="utf-8",
        )

    def json_run(self, *args):
        run = self.run_cli(*args, "--json")
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_sample_summary_cycles_order_and_deterministic_json(self):
        args = ("graph", SAMPLE, "--topological", "--cycles")
        result = self.json_run(*args)
        self.assertEqual(result, self.json_run(*args))
        self.assertEqual((result["schema_version"], result["report_kind"]), (1, "knowledge_graph"))
        self.assertEqual((result["metrics"]["nodes"], result["metrics"]["edges"]), (13, 12))
        self.assertEqual(len(result["cycles"]), 1)
        self.assertFalse(result["topological"]["complete"])
        self.assertEqual(len(result["topological"]["blocked"]), 2)
        self.assertIn("cyclic components 1", self.run_cli("graph", SAMPLE, "--summary").stdout)

    def test_impact_shortest_path_and_projection(self):
        impact = self.json_run("impact", SAMPLE, "--file", r"shop\database.py")["impact"]
        self.assertEqual((impact["total"], len(impact["direct"]), len(impact["indirect"])), (5, 2, 3))
        self.assertEqual(impact["distances"]["module:main.py"], 3)
        self.assertEqual(self.json_run("impact", SAMPLE, "--file", "shop/database.py",
                                       "--depth", 1)["impact"]["total"], 2)
        path = self.json_run("path", SAMPLE, "--source", "main.py", "--target",
                             "shop/database.py")["shortest_path"]
        self.assertEqual(path["path"], ["module:main.py", "module:shop/checkout.py",
                                       "module:shop/payment.py", "module:shop/database.py"])
        self.assertEqual(len(path["evidence"]), 3)
        calls = self.json_run("graph", SAMPLE, "--type", "calls")
        self.assertEqual(len(calls["summary"]["mutual_recursion"]), 1)
        self.assertEqual(self.json_run("graph", SAMPLE, "--type", "inheritance")["summary"]
                         ["maximum_inheritance_depth"], 1)
        self.assertEqual(self.run_cli("path", SAMPLE, "--source", "missing", "--target", "main").returncode, 1)
        self.assertEqual(self.run_cli("graph", SAMPLE, "--type", "calls", "--topological").returncode, 2)

    def test_export_output_and_existing_schemas(self):
        with TemporaryDirectory() as folder:
            out = Path(folder) / "graph.json"
            written = self.run_cli("graph", SAMPLE, "--json", "--output", out, "--verbose")
            self.assertEqual(written.returncode, 0, written.stderr)
            self.assertEqual(json.loads(written.stdout), json.loads(out.read_bytes()))
            self.assertIn("Analyzed", written.stderr)
            self.assertEqual(self.run_cli("graph", SAMPLE, "--output", out).returncode, 1)
            diagram_result = self.run_cli("graph", SAMPLE, "--export", "dot", "--output",
                                          out, "--overwrite", "--node-limit", 2)
            self.assertEqual(diagram_result.returncode, 0, diagram_result.stderr)
            self.assertIn("Truncated: 11", diagram_result.stdout)
            self.assertIn("digraph nexus", out.read_text(encoding="utf-8"))
        exported = self.run_cli("graph", SAMPLE, "--export", "json", "--subgraph", "main.py",
                                "--subgraph", "shop/checkout.py")
        self.assertEqual(exported.returncode, 0, exported.stderr)
        report = json.loads(exported.stdout)
        self.assertEqual((len(report["nodes"]), len(report["edges"])), (2, 1))
        scan = self.json_run("scan", SAMPLE)
        analyzed = self.json_run("analyze", SAMPLE)
        self.assertNotIn("report_kind", scan)
        self.assertEqual(analyzed["report_kind"], "python_analysis")
        self.assertNotIn("bindings", analyzed["files"][0])
        self.assertTrue(all("column" not in imported for file in analyzed["files"]
                            for imported in file["imports"]))

    def test_diagram_escaping_and_truncation(self):
        graph = DirectedGraph()
        graph.add_node(GraphNode("a", 'x"]\nclick evil "javascript:alert(1)"\n%%{init}', path="a.py"))
        graph.add_node(GraphNode("b", "café\\N"))
        graph.add_node(GraphNode("c", "hidden"))
        graph.add_edge("a", "b")
        export = select_export(graph, "dependencies", GraphConfig(2))
        original = list(diagram(export, format="mermaid"))
        self.assertIn("  n0 -->|IMPORTS| n1", original)
        self.assertTrue(all("\n" not in line for line in original))
        self.assertFalse(any('click evil "' in line or "%%{init}" in line for line in original))
        self.assertTrue(any("%22%5D%0A" in line for line in original))
        dot = "\n".join(diagram(export, format="dot"))
        self.assertIn('x\\"', dot)
        self.assertIn('café\\\\N', dot)
        self.assertNotIn("\nclick evil", dot)
        self.assertEqual(export.omitted_nodes, 1)
