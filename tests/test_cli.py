"""Verify exit codes, terminal output and report files."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from nexus.cli import main
from nexus import __version__


class CliTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="nexus cli ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / "main.PY").write_bytes(b"print(1)\n")
        (self.root / "custom").mkdir()
        (self.root / "custom" / "hidden.py").write_bytes(b"hidden\n")

    def run_cli(self, *args, encoding="utf-8"):
        return subprocess.run(
            [sys.executable, "-m", "nexus", *map(str, args)],
            env={**os.environ, "PYTHONIOENCODING": encoding},
            capture_output=True, encoding=encoding,
        )

    def test_help_version_and_invalid_argument(self):
        self.assertIn("scan", self.run_cli("--help").stdout)
        self.assertEqual(self.run_cli("--version").stdout.strip(), f"NEXUS {__version__}")
        self.assertEqual(self.run_cli("scan", self.root, "--depth", "-1").returncode, 2)
        error = self.run_cli("scan", self.root / "missing")
        self.assertEqual(error.returncode, 1)
        self.assertIn("NEXUS", error.stderr)

    def test_dashboard_with_ascii_fallback(self):
        result = self.run_cli("scan", self.root, "--tree", "--depth", 1, "--sizes",
                              "--exclude", "custom", encoding="ascii")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("`-- main.PY (9 B)", result.stdout)
        self.assertNotIn("hidden.py", result.stdout)

    def test_json_output_and_stderr(self):
        output = self.root / "report.json"
        result = self.run_cli("scan", self.root, "--json", "--tree", "--duplicates",
                              "--output", output, "--verbose")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload, json.loads(output.read_text(encoding="utf-8")))
        self.assertEqual(payload["stats"]["total_files"], 2)
        self.assertEqual(payload["duplicate_groups"], [])
        self.assertIn("Scanning", result.stderr)
        self.assertIn("tree", payload)

    def test_overwrite_and_self_exclusion(self):
        output = self.root / "report.json"
        output.write_bytes(b"keep")
        refused = self.run_cli("scan", self.root, "--output", output)
        self.assertEqual(refused.returncode, 1)
        self.assertEqual(output.read_bytes(), b"keep")
        overwritten = self.run_cli("scan", self.root, "--output", output, "--overwrite")
        self.assertEqual(overwritten.returncode, 0, overwritten.stderr)
        report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(report["stats"]["total_files"], 2)
        self.assertNotIn("report.json", [item["path"] for item in report["files"]])

    def test_cancellation(self):
        with patch("nexus.cli.RepositoryScanner.scan", side_effect=KeyboardInterrupt):
            with patch("nexus.cli.diagnostic_logger") as logger:
                self.assertEqual(main(["scan", str(self.root)]), 130)
                logger.return_value.error.assert_called_once_with("Scan cancelled.")
