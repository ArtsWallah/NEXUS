"""Regression tests for scan boundaries, changing files, and report destinations."""
import codecs
import io
import json
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus.cli import main
from nexus.core.scanner import RepositoryScanner
from nexus.core.tree_builder import TreeBuilder
from nexus.reports.report_generator import save_json, write_json
from nexus.utils.constants import CHUNK_SIZE, TEXT_LIMIT


class RegressionTests(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        # Path mocks must match the canonical paths used by repository discovery.
        self.root = Path(workspace.name).resolve()

    def add(self, relative: str, data: bytes) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_deep_scan_and_tree(self):
        deep = "/".join(["d"] * 70)
        self.add(f"{deep}/last.py", b"x\n")
        (self.root / deep / "empty").mkdir()
        result = RepositoryScanner().scan(self.root)
        self.assertEqual(result.stats.total_subdirectories, 71)
        self.assertEqual(result.files[0].path, f"{deep}/last.py")
        lines = list(TreeBuilder().lines(result, ascii_only=True))
        self.assertEqual(len(lines), 73)
        self.assertTrue(lines[-2].endswith("|-- empty/"))
        self.assertTrue(lines[-1].endswith("`-- last.py"))
        self.assertEqual(len(list(TreeBuilder().lines(result, max_depth=4))), 5)

        # Reach beyond the usual recursion limit without depending on OS path limits.
        directories = ["/".join(["d"] * depth) for depth in range(1, 1101)]
        synthetic = replace(result, directories=directories, files=[])
        self.assertEqual(sum(1 for _ in TreeBuilder().lines(synthetic)), 1101)

    def test_percentages_and_casefolded_exclusions(self):
        self.add("nested/HIDDEN/item.py", b"x")
        self.add("nested/cache/another.py", b"x")
        self.add("hidden.py", b"x")
        self.add("CAFÉ.pY", b"x")
        self.add("workflow.KsH", b"x")
        self.add("shell.sh", b"x")
        self.add("image.png", b"binary")
        self.add("opaque.data", b"\x00")
        (self.root / "nested" / "vacant").mkdir()
        result = RepositoryScanner(["Hidden", "CACHE"]).scan(self.root)
        self.assertEqual(result.directories, ["nested", "nested/vacant"])
        self.assertEqual(result.stats.total_files, 6)
        self.assertIn("CAFÉ.pY", [file.path for file in result.files])
        groups = {group.language: group for group in result.stats.languages}
        self.assertEqual(set(groups), {"Python", "Shell", "Binary"})
        for group in groups.values():
            self.assertEqual(group.file_count, 2)
            self.assertAlmostEqual(group.percentage, 100 / 3)
        self.assertAlmostEqual(sum(group.percentage for group in groups.values()), 100)

    def test_duplicate_storage_and_repeatability(self):
        for name, data in (
            ("c", b"same"), ("a", b"same"), ("b", b"same"), ("d", b"diff"),
            ("n", b"123456789"), ("m", b"123456789"), ("zero", b""),
        ):
            self.add(f"{name}.txt", data)
        scanner = RepositoryScanner()
        results = [scanner.scan(self.root, duplicates=True) for _ in range(2)]
        reports = []
        for result in results:
            self.assertEqual(result.redundant_copies, 3)
            self.assertEqual(result.recoverable_bytes, 17)
            self.assertEqual(
                [(group.paths, group.recoverable_bytes) for group in result.duplicate_groups],
                [(["m.txt", "n.txt"], 9), (["a.txt", "b.txt", "c.txt"], 8)],
            )
            stream = io.StringIO()
            normalized = replace(result, scanned_at="", duration_seconds=0)
            write_json(stream, normalized, TreeBuilder().lines(result))
            reports.append(stream.getvalue())
        self.assertEqual(reports[0], reports[1])

    def test_byte_limit_and_decoder_boundaries(self):
        self.add("exact.txt", b"x" * TEXT_LIMIT)
        self.add("over.txt", b"x" * (TEXT_LIMIT + 1))
        self.add("broken.txt", b"a" * CHUNK_SIZE + b"\xe2\x82")
        self.add("split_utf8.txt", b"a" * (CHUNK_SIZE - 1) + "é\n\n".encode())
        self.add("split_crlf.txt", b" " * (CHUNK_SIZE - 1) + b"\r\nlast\r")
        self.add("broken_utf16.txt", codecs.BOM_UTF16_LE + b"\x61")
        result = RepositoryScanner().scan(self.root)
        items = {item.name: item for item in result.files}
        self.assertEqual(items["exact.txt"].physical_lines, 1)
        self.assertEqual(items["over.txt"].status, "too_large")
        for name in ("broken.txt", "broken_utf16.txt"):
            self.assertEqual(items[name].status, "encoding_error")
            self.assertIsNone(items[name].physical_lines)
        for name in ("split_utf8.txt", "split_crlf.txt"):
            self.assertEqual(items[name].physical_lines, 2)
            self.assertEqual(items[name].blank_lines, 1)

    def test_disappearing_file_produces_warning_and_scan_continues(self):
        lost = self.add("lost.txt", b"same")
        self.add("present.txt", b"same")
        original = Path.open

        def open_file(path, *args, **kwargs):
            if path == lost and path.exists():
                path.unlink()
            return original(path, *args, **kwargs)

        with patch.object(Path, "open", open_file):
            result = RepositoryScanner().scan(self.root, duplicates=True)
        self.assertEqual(result.stats.skipped_files, ["lost.txt"])
        self.assertEqual(result.stats.total_files, 2)
        self.assertEqual(result.stats.physical_lines, 1)
        self.assertEqual(result.duplicate_groups, [])
        self.assertEqual(
            {(warning.path, warning.code) for warning in result.warnings},
            {("lost.txt", "missing"), ("lost.txt", "hash_skipped")},
        )

    def test_growth_does_not_read_beyond_original_size(self):
        path = self.add("growing.txt", b"x")
        original_open = Path.open

        class ReadBudget(io.BytesIO):
            def read(self, size=-1):
                if not 0 <= size <= 1 - self.tell():
                    raise AssertionError("Read exceeded the original one-byte budget")
                return super().read(size)

        def open_file(candidate, *args, **kwargs):
            if candidate == path:
                with original_open(candidate, "ab") as stream:
                    stream.write(b"\nmore")
                return ReadBudget(b"x\nmore")
            return original_open(candidate, *args, **kwargs)

        with patch.object(Path, "open", open_file):
            result = RepositoryScanner().scan(self.root)
        self.assertEqual(result.files[0].status, "changed")
        self.assertIsNone(result.files[0].physical_lines)

    def test_output_validation_before_scan(self):
        file_parent = self.add("file.txt", b"keep")
        for output in (self.root, self.root / "missing" / "out.json", file_parent / "out.json"):
            with self.subTest(output=output):
                with patch("nexus.cli.RepositoryScanner.scan") as scan:
                    with patch("nexus.cli.diagnostic_logger"):
                        status = main(["scan", str(self.root), "--output", str(output), "--overwrite"])
                self.assertEqual(status, 1)
                scan.assert_not_called()
        with patch.object(Path, "expanduser", side_effect=RuntimeError):
            with patch("nexus.cli.diagnostic_logger") as logger:
                self.assertEqual(main(["scan", str(self.root), "--output", "~/out.json"]), 1)
                self.assertIn("home directory", str(logger.return_value.error.call_args))
        self.assertEqual(file_parent.read_bytes(), b"keep")

    def test_output_home_path_is_used_and_excluded(self):
        self.add("existing.json", b"{}")
        self.add("source.py", b"x")
        original = Path.expanduser

        def expanduser(path):
            if path == Path("~/existing.json"):
                return self.root / "existing.json"
            return original(path)

        with patch.object(Path, "expanduser", expanduser), redirect_stdout(io.StringIO()):
            self.assertEqual(main([
                "scan", str(self.root), "--json", "--output", "~/existing.json", "--overwrite",
            ]), 0)
        report = json.loads((self.root / "existing.json").read_text(encoding="utf-8"))
        self.assertEqual([item["path"] for item in report["files"]], ["source.py"])

    def test_failed_overwrite_preserves_existing_report(self):
        output = self.add("existing.json", b"keep")
        result = RepositoryScanner().scan(self.root)
        with patch("nexus.reports.report_generator.write_json", side_effect=OSError("failed")):
            with self.assertRaises(OSError):
                save_json(output, result, overwrite=True)
        self.assertEqual(output.read_bytes(), b"keep")
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ["existing.json"])
