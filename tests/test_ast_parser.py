"""Exercise Python grammar, source limits, and filesystem failures."""
import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nexus.analysis.ast_parser import PythonASTParser
from nexus.analysis.config import AnalysisConfig
from nexus.analysis.engine import AnalysisEngine


class PythonASTParserTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="nexus ast ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.parser = PythonASTParser(AnalysisConfig())

    def parse(self, data: bytes, name: str = "café.PY", parser=None):
        path = self.root / name
        path.write_bytes(data)
        return (parser or self.parser).parse(path, name, path.stat())

    def test_empty_and_encoded_source(self):
        empty = self.parse(b"")
        self.assertEqual((empty.status, empty.physical_lines, empty.tree.body), ("analyzed", 0, []))
        latin = self.parse(b"# coding: latin-1\r\nd\xe9faut = 1\r")
        self.assertEqual((latin.status, latin.physical_lines), ("analyzed", 2))
        self.assertEqual(latin.tree.body[0].targets[0].id, "défaut")

    def test_invalid_syntax_and_encoding_do_not_export_diagnostics_source(self):
        bad = self.parse(b"SECRET = [\n")
        self.assertEqual(bad.warning.code, "syntax_error")
        self.assertEqual(bad.warning.line, 1)
        self.assertNotIn("SECRET", bad.warning.message)
        for data in (b"# coding: nope\n", b"x = '\xff'\n", b"\xef\xbb\xbf# coding: latin-1"):
            with self.subTest(data=data):
                invalid = self.parse(data)
                self.assertEqual(invalid.warning.code, "encoding_error")

    def test_source_and_node_limits(self):
        with patch("nexus.analysis.ast_parser.ast.parse") as parse:
            result = self.parse(b"# " + b"x" * 8192, parser=PythonASTParser(
                AnalysisConfig(max_source_bytes=128),
            ))
        self.assertEqual((result.status, result.warning.code), ("skipped", "source_limit"))
        parse.assert_not_called()
        result = self.parse(b"x = 1\n", parser=PythonASTParser(AnalysisConfig(max_ast_nodes=2)))
        self.assertEqual((result.status, result.warning.code), ("skipped", "ast_limit"))

    def test_missing_permission_and_resource_errors(self):
        path = self.root / "gone.py"
        path.write_bytes(b"x = 1\n")
        info = path.stat()
        path.unlink()
        self.assertEqual(self.parser.parse(path, path.name, info).warning.code, "missing")
        with patch.object(Path, "open", side_effect=PermissionError):
            other = self.root / "other.py"
            with patch.object(Path, "lstat", return_value=info):
                self.assertEqual(self.parser.parse(other, other.name, info).warning.code, "unreadable")
        for error in (RecursionError, MemoryError, OverflowError):
            with patch("nexus.analysis.ast_parser.ast.parse", side_effect=error):
                self.assertEqual(self.parse(b"x=1").warning.code, "parser_resource")

    def test_one_parse_per_eligible_file_and_continues(self):
        for name, content in (("good.py", "def f(): return 1"), ("bad.py", "def"),
                              ("empty.pyi", ""), ("ignored.txt", "def g(): pass")):
            (self.root / name).write_text(content, encoding="utf-8")
        (self.root / "Ignored").mkdir()
        (self.root / "Ignored" / "excluded.py").write_text("def hidden(): pass", encoding="utf-8")
        with patch("nexus.analysis.ast_parser.ast.parse", wraps=ast.parse) as parse:
            result = AnalysisEngine(exclusions=["ignored"]).analyze(self.root)
        self.assertEqual(parse.call_count, 3)
        self.assertEqual((result.summary.discovered, result.summary.analyzed, result.summary.failed),
                         (3, 2, 1))
        self.assertEqual([file.path for file in result.files], ["bad.py", "empty.pyi", "good.py"])

    def test_python_310_grammar(self):
        result = self.parse(b"try:\n    pass\nexcept* ValueError:\n    pass\n")
        self.assertEqual(result.warning.code, "syntax_error")
