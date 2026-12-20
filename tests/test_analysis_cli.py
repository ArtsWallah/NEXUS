"""Verify Phase 2 CLI behavior, report safety and the Phase 1 boundary."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class AnalysisCliTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="nexus cli analysis ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.marker = self.root / "execution-marker"
        (self.root / "main.py").write_text(
            "from pathlib import Path\n"
            f"Path({str(self.marker)!r}).write_text('SYNTHETIC_LITERAL_SENTINEL')\n"
            "class Calculator:\n"
            "    def calculate(self, amount=123456789):\n"
            "        '''SYNTHETIC_DOCSTRING_SENTINEL'''\n"
            "        return amount\n"
            "def login(value):\n"
            "    return value\n",
            encoding="utf-8",
        )
        (self.root / "bad.py").write_text("broken = (SYNTHETIC_ERROR_SECRET\n", encoding="utf-8")
        (self.root / "excluded").mkdir()
        (self.root / "excluded" / "other.py").write_text("def hidden(): pass", encoding="utf-8")

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "nexus", *map(str, args)],
                              capture_output=True, encoding="utf-8")

    def test_analysis_json_saved_and_deterministic_without_execution(self):
        output = self.root / "analysis.json"
        first = self.run_cli("analyze", self.root, "--exclude", "excluded", "--json",
                             "--output", output, "--verbose")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("Analyzed 1/2", first.stderr)
        one = json.loads(first.stdout)
        self.assertEqual(one, json.loads(output.read_bytes()))
        self.assertEqual((one["schema_version"], one["report_kind"]), (1, "python_analysis"))
        self.assertEqual(one["summary"]["failed"], 1)
        self.assertEqual(len(one["summary"]["most_complex_symbol_ids"]), 2)
        for secret in ("SYNTHETIC_LITERAL_SENTINEL", "SYNTHETIC_DOCSTRING_SENTINEL",
                       "SYNTHETIC_ERROR_SECRET", "123456789", json.dumps(str(self.root))[1:-1]):
            self.assertNotIn(secret, first.stdout)
        self.assertFalse(self.marker.exists())
        second = self.run_cli("analyze", self.root, "--exclude", "excluded", "--json")
        two = json.loads(second.stdout)
        del one["duration_seconds"], two["duration_seconds"]
        self.assertEqual(one, two)

    def test_all_dashboard_sections_and_limits(self):
        outcome = self.run_cli(
            "analyze", self.root, "--file", "main.py", "--summary", "--functions",
            "--classes", "--imports", "--complexity", "--quality", "--calls", "--top", 1,
        )
        self.assertEqual(outcome.returncode, 0, outcome.stderr)
        for section in ("REPOSITORY ANALYSIS", "CODE STRUCTURE", "DOCUMENTATION",
                        "FUNCTIONS AND METHODS", "CLASSES", "IMPORTS", "COMPLEXITY",
                        "CODE QUALITY", "CALLS"):
            self.assertIn(section, outcome.stdout)
        self.assertNotIn("bad.py", outcome.stdout)

    def test_search_qualified_partial_type_and_file(self):
        outcome = self.run_cli(
            "search", self.root, "--name", "calculator.calc", "--qualified", "--partial",
            "--ignore-case", "--type", "method", "--file", "main.py", "--json",
        )
        self.assertEqual(outcome.returncode, 0, outcome.stderr)
        payload = json.loads(outcome.stdout)
        self.assertEqual((payload["report_kind"], payload["matched"]), ("symbol_search", 1))
        self.assertEqual(payload["symbols"][0]["qualified_name"], "Calculator.calculate")
        self.assertIn("0 matches", self.run_cli("search", self.root, "--name", "missing").stdout)
        for args in (("search", self.root), ("analyze", self.root, "--complexity-bands", "1,1,3")):
            self.assertEqual(self.run_cli(*args).returncode, 2)

    def test_output_protection_and_legacy_scan_schema(self):
        output = self.root / "report.json"
        output.write_bytes(b"keep")
        self.assertEqual(self.run_cli("analyze", self.root, "--output", output).returncode, 1)
        self.assertEqual(output.read_bytes(), b"keep")
        self.assertEqual(self.run_cli("analyze", self.root, "--output", output, "--overwrite").returncode, 0)
        source = self.root / "main.py"
        before = source.read_bytes()
        self.assertEqual(self.run_cli("analyze", self.root, "--output", source, "--overwrite").returncode, 1)
        self.assertEqual(source.read_bytes(), before)
        phase_one = self.run_cli("scan", self.root, "--json")
        self.assertEqual(phase_one.returncode, 0, phase_one.stderr)
        payload = json.loads(phase_one.stdout)
        self.assertEqual(payload["schema_version"], 1)
        self.assertIn("stats", payload)
        self.assertNotIn("report_kind", payload)
        self.assertNotIn("summary", payload)

    def test_bundled_example_matches_documented_expectations(self):
        sample = Path(__file__).resolve().parents[1] / "examples" / "analysis_sample"
        outcome = self.run_cli("analyze", sample, "--json")
        self.assertEqual(outcome.returncode, 0, outcome.stderr)
        report = json.loads(outcome.stdout)
        summary = report["summary"]
        for key, expected in {
            "analyzed": 4, "classes": 2, "functions": 7, "methods": 5,
            "nested_functions": 2, "imports": 6, "calls": 18, "average_complexity": 2.5,
            "max_complexity": 12, "max_nesting": 6, "findings": 10,
        }.items():
            self.assertEqual(summary[key], expected, key)
        self.assertEqual(report["warnings"], [])
