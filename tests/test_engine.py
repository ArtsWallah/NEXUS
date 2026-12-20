"""Exercise the scanner against temporary repositories."""
import codecs
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from nexus.core.language_detector import LanguageDetector
from nexus.core.scanner import RepositoryScanner
from nexus.core.tree_builder import TreeBuilder
from nexus.reports.report_generator import write_json


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="nexus tests ")
        self.addCleanup(directory.cleanup)
        # Scanner discovery resolves the root, including Windows short path aliases.
        self.root = Path(directory.name).resolve()

    def add(self, relative: str, content: bytes = b"") -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def test_empty_repository(self):
        result = RepositoryScanner().scan(self.root)
        self.assertEqual((result.stats.total_files, result.stats.total_size), (0, 0))
        self.assertIsNone(result.stats.physical_lines)
        self.assertIsNone(result.duplicate_groups)
        self.assertEqual(list(TreeBuilder().lines(result)), [self.root.name])

    def test_nested_excluded_unicode_and_spaces(self):
        self.add("nested/app.PY", b"a\r\n\r\nb")
        self.add("nested/deeper/café.json", b"{}")
        self.add("nested/Ignore_Me/hidden.py")
        self.add(".GIT/config")
        self.add("env/data")
        (self.root / "empty folder").mkdir()
        result = RepositoryScanner(["ignore_me"]).scan(self.root)
        self.assertEqual(result.directories, ["empty folder", "nested", "nested/deeper"])
        self.assertEqual([item.path for item in result.files], ["nested/app.PY", "nested/deeper/café.json"])
        self.assertEqual(result.stats.total_size, 8)
        self.assertEqual(result.stats.total_subdirectories, 3)
        self.assertEqual((result.stats.physical_lines, result.stats.blank_lines, result.stats.nonblank_lines),
                         (4, 1, 3))
        self.assertEqual(result.stats.primary_programming_language, "Python")
        self.assertEqual([group.percentage for group in result.stats.languages], [50, 50])

    def test_invalid_roots(self):
        scanner = RepositoryScanner()
        with self.assertRaises(FileNotFoundError):
            scanner.scan(self.root / "missing")
        with self.assertRaises(ValueError):
            scanner.scan(self.add("file.py"))

    def test_language_detection(self):
        detector = LanguageDetector()
        for name, expected in (
            ("A.PY", ("Python", "programming")), ("Dockerfile.prod", ("Dockerfile", "configuration")),
            (".env.local", ("Configuration", "configuration")), ("x.md", ("Markdown", "documentation")),
            ("x.XML", ("XML", "markup")), ("README", ("Plain Text", "documentation")),
            ("unknown", ("Unknown", "unknown")), ("x.PNG", ("Binary", "binary")),
        ):
            with self.subTest(name=name):
                self.assertEqual(detector.detect(name), expected)

    def test_statuses_and_warnings(self):
        self.add("empty.py")
        self.add("large.txt", b"x" * 21)
        self.add("bad.py", b"\xff\xfe\xff")
        self.add("opaque.unknown", b"a\x00b")
        self.add("image.png", b"header")
        result = RepositoryScanner(max_text_bytes=20).scan(self.root)
        items = {item.name: item for item in result.files}
        self.assertEqual(result.stats.empty_files, ["empty.py"])
        self.assertEqual(items["empty.py"].physical_lines, 0)
        self.assertEqual(items["large.txt"].status, "too_large")
        self.assertIsNone(items["large.txt"].is_binary)
        self.assertEqual(items["bad.py"].status, "encoding_error")
        self.assertTrue(items["opaque.unknown"].is_binary)
        self.assertTrue(items["image.png"].is_binary)
        self.assertEqual({warning.code for warning in result.warnings}, {"too_large", "encoding_error"})

    def test_default_limit_and_streaming_lines(self):
        self.add("large.txt", b"A" * (2 * 1024 * 1024 + 1))
        self.add("chunked.txt", b"A" + b" " * (2 * 65536) + b"\r\n\r \t")
        self.add("with_bom.txt", codecs.BOM_UTF16_LE + "one\rtwo\n\n".encode("utf-16-le"))
        result = RepositoryScanner().scan(self.root)
        self.assertEqual([item.physical_lines for item in result.files], [3, None, 3])
        self.assertEqual(result.stats.blank_lines, 3)
        self.assertEqual(result.stats.nonblank_lines, 3)

    def test_duplicates_and_distinct_same_size_files(self):
        self.add("a.txt", b"same")
        self.add("b.txt", b"same")
        self.add("c.txt", b"diff")
        self.add("different.txt", b"different length")
        self.add("zero.txt")
        self.add("other/zero.txt")
        result = RepositoryScanner().scan(self.root, duplicates=True)
        self.assertEqual(len(result.duplicate_groups), 1)
        self.assertEqual(result.duplicate_groups[0].paths, ["a.txt", "b.txt"])
        self.assertEqual(result.redundant_copies, 1)
        self.assertEqual(result.recoverable_bytes, 4)
        self.assertEqual(len(result.stats.empty_files), 2)

    def test_tree_and_json(self):
        self.add("A/nested/x.py", b"x")
        self.add("b.py", b"SECRET_FIXTURE")
        result = RepositoryScanner().scan(self.root)
        tree = TreeBuilder()
        self.assertEqual(list(tree.lines(result, max_depth=0)), [self.root.name])
        self.assertEqual(list(tree.lines(result, max_depth=1, ascii_only=True, show_sizes=True)),
                         [self.root.name, "|-- A/", "`-- b.py (14 B)"])
        stream = io.StringIO()
        write_json(stream, result, tree.lines(result))
        report = json.loads(stream.getvalue())
        self.assertEqual(report["schema_version"], 1)
        self.assertIn("x.py", "\n".join(report["tree"]))
        self.assertNotIn("SECRET_FIXTURE", stream.getvalue())

    def test_permission_errors(self):
        denied = self.add("denied.txt", b"text")
        self.add("ok.txt", b"ok")
        self.add("blocked/secret.py", b"x")
        original_open = Path.open
        original_scandir = os.scandir

        def open_file(path, *args, **kwargs):
            if path == denied:
                raise PermissionError
            return original_open(path, *args, **kwargs)

        def scandir(path):
            if path == self.root / "blocked":
                raise PermissionError
            return original_scandir(path)

        with patch.object(Path, "open", open_file), patch("nexus.core.discovery.os.scandir", scandir):
            result = RepositoryScanner().scan(self.root)
        self.assertEqual(result.stats.total_files, 2)
        self.assertEqual({warning.code for warning in result.warnings}, {"unreadable", "directory_error"})

    def test_symbolic_links(self):
        target = self.add("file.txt", b"contents")
        try:
            (self.root / "cycle").symlink_to(self.root, target_is_directory=True)
            (self.root / "alias.txt").symlink_to(target)
        except (OSError, NotImplementedError) as error:
            self.skipTest(str(error))
        result = RepositoryScanner().scan(self.root)
        self.assertEqual(result.stats.total_files, 1)
        self.assertEqual([warning.code for warning in result.warnings], ["link", "link"])

    @unittest.skipUnless(os.name == "nt", "Windows junctions")
    def test_windows_junction(self):
        with tempfile.TemporaryDirectory() as outside:
            link = self.root / "junction"
            created = subprocess.run(
                ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), outside],
                capture_output=True,
            )
            if created.returncode:
                self.skipTest("Could not create a junction on this filesystem")
            try:
                result = RepositoryScanner().scan(self.root)
                self.assertEqual(result.directories, [])
                self.assertEqual([warning.code for warning in result.warnings], ["link"])
                with self.assertRaises(ValueError):
                    RepositoryScanner().scan(link)
            finally:
                link.rmdir()
