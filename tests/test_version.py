"""Keep the package metadata source and CLI version aligned."""
import re
import subprocess
import sys
import unittest
from pathlib import Path

from nexus import __version__


class VersionTests(unittest.TestCase):
    def test_package_metadata_and_cli_use_the_same_version(self):
        metadata = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(
            encoding="utf-8",
        )
        project = re.search(r"(?ms)^\[project\]\n(.*?)(?=^\[|\Z)", metadata).group(1)
        self.assertNotRegex(project, r"(?m)^\s*version\s*=")
        self.assertRegex(project, r'(?m)^dynamic\s*=\s*\["version"\]')
        self.assertRegex(metadata, r'(?m)^version\s*=\s*\{attr\s*=\s*"nexus\.__version__"\}')
        output = subprocess.check_output([sys.executable, "-m", "nexus", "--version"], text=True)
        self.assertEqual(output.strip(), f"NEXUS {__version__}")
