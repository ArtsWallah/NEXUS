"""Check symbol extraction, scope-sensitive imports, calls and searches."""
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
import unittest

from nexus.analysis.engine import AnalysisEngine
from nexus.analysis.symbol_index import SymbolIndex


class CodeAnalysisTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="nexus analysis ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def add(self, name: str, source: str):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dedent(source).lstrip("\n"), encoding="utf-8")

    def test_symbols_parameters_locations_and_duplicate_scopes(self):
        self.add("app.py", '''
        CONSTANT = "PRIVATE_SENTINEL"
        first, *rest = []
        class Outer(Base[Item]):
            attribute: str = "literal"
            @staticmethod
            async def task(a: int, /, b: "SECRET", *args, c: list[int], **kwargs) -> int | None:
                """Private docstring text."""
                def local():
                    class Inner:
                        pass
                    return Inner
                return local()
            @classmethod
            def build(cls):
                return cls()
            def build(self):
                return self
        def build():
            pass
        ''')
        self.add("other.py", "def build(): pass\n")
        result = AnalysisEngine().analyze(self.root)
        index = SymbolIndex(item for file in result.files for item in file.symbols)
        task, = index.search("Outer.task", qualified=True)
        self.assertEqual((task.line, task.end_line, task.physical_lines), (6, 12, 7))
        self.assertEqual((task.kind, task.is_async, task.documented), ("static_method", True, True))
        self.assertEqual(task.decorators, ["staticmethod"])
        self.assertEqual(task.parameter_count, 5)
        self.assertEqual([parameter.kind for parameter in task.parameters], [
            "positional_only", "positional_or_keyword", "variadic_positional",
            "keyword_only", "variadic_keyword",
        ])
        self.assertEqual([parameter.annotation for parameter in task.parameters],
                         ["int", "<literal>", None, "list[int]", None])
        self.assertEqual(task.returns, "int | None")
        outer, = index.classes("Outer")
        self.assertEqual(outer.bases, ["Base[Item]"])
        self.assertEqual(task.parent_id, outer.id)
        self.assertEqual(index.classes("Inner")[0].parent_scope, "Outer.task.local")
        builds = index.search("build")
        self.assertEqual(len({item.id for item in builds}), 4)
        self.assertEqual({item.kind for item in builds}, {"class_method", "method", "function"})
        self.assertEqual(len(index.functions("build")), 2)
        self.assertEqual([item.name for item in index.search("REST", ignore_case=True)], ["rest"])
        self.assertEqual(len(index.search("outer", qualified=True, partial=True, ignore_case=True)), 7)
        self.assertEqual(len(index.search(file="other.py", kind="function")), 1)
        self.assertEqual(result.summary.methods, 3)
        self.assertEqual(result.summary.nested_functions, 1)
        self.assertEqual({item.name for item in index.search(kind="attribute")}, {"attribute"})

    def test_import_classification_aliases_wildcard_and_shadowing(self):
        self.add("src/pkg/__init__.py", "")
        self.add("src/pkg/helpers.py", "")
        self.add("json.py", "")
        self.add("src/pkg/nested/use.py", '''
        import os as operating_system, sys
        import json
        from ..helpers import *
        from .. import helpers as h
        from .missing import value
        from ...escape import wrong
        from collections import defaultdict as dd
        import probable_example_dependency
        def local():
            from pathlib import Path
        ''')
        result = AnalysisEngine().analyze(self.root, file=r"src\pkg\nested\use.py")
        imports = result.files[0].imports
        self.assertEqual(len(imports), 10)
        self.assertEqual((imports[0].module, imports[0].alias), ("os", "operating_system"))
        self.assertEqual(imports[2].classification, "local")
        self.assertTrue(imports[2].shadows_stdlib)
        self.assertEqual((imports[3].symbol, imports[3].absolute_module, imports[3].level),
                         ("*", "pkg.helpers", 2))
        self.assertEqual((imports[4].module, imports[4].alias, imports[4].classification),
                         (None, "h", "local"))
        self.assertEqual([item.classification for item in imports[5:]],
                         ["unresolved", "unresolved", "standard_library",
                          "probable_third_party", "standard_library"])
        self.assertEqual(imports[-1].parent_scope, "local")
        self.assertEqual(result.summary.unique_modules, 10)

    def test_call_types_headers_nested_and_dynamic(self):
        self.add("app.py", '''
        import os as operating_system
        top(inner())
        @decorate(make_option())
        def checkout(default=default_call()):
            validate_user()
            payment.process()
            operating_system.path.join("private")
            factory().run()
            def helper():
                inner()
            return lambda: deferred()
        ''')
        result = AnalysisEngine().analyze(self.root)
        calls = result.files[0].calls
        by_name = {call.callee: call for call in calls}
        for name in ("top", "decorate", "make_option", "default_call"):
            self.assertEqual(by_name[name].caller, "<module>")
        self.assertEqual(by_name["validate_user"].call_type, "direct")
        self.assertEqual(by_name["payment.process"].call_type, "method")
        self.assertEqual(by_name["operating_system.path.join"].call_type, "module_qualified")
        self.assertEqual(by_name["operating_system.path.join"].resolution, "unresolved")
        self.assertEqual(by_name[None].resolution, "dynamic")
        self.assertEqual(by_name["inner"].caller, "checkout.helper")
        self.assertTrue(by_name["deferred"].caller.startswith("checkout.<lambda@"))
        self.assertTrue(all(call.line > 0 for call in calls))
