"""Check module, lexical call and class resolution with synthetic Python."""
import ast
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
import unittest
from unittest.mock import patch

from nexus.analysis.engine import AnalysisEngine
from nexus.graph.engine import GraphEngine
from nexus.graph.relations import module_id


class ResolutionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="nexus graph ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def add(self, path: str, source: str) -> None:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(dedent(source).lstrip("\n"), encoding="utf-8")

    def test_layout_aliases_shadowing_wildcard_and_ambiguity(self):
        self.add("src/pkg/__init__.py", "")
        self.add("src/pkg/tool.py", "def job(): pass")
        self.add("src/pkg/nested/use.py", "from .. import tool\nfrom ..tool import *\n")
        self.add("src/ns/helper.py", "def help_me(): pass")
        self.add("src/pkg/tool.pyi", "def job(): ...")
        self.add("src/json.py", "")
        self.add("main.py", """
            import json
            import pkg.tool
            import ns
            import ns.helper
            from pkg import tool as renamed
            import decimal
            import not_installed_example
        """)
        engine = GraphEngine.from_repository(self.root)
        resolver = engine.resolver
        self.assertEqual(resolver.package_initializers["pkg"], ["src/pkg/__init__.py"])
        self.assertEqual(resolver.file_to_module["src/ns/helper.py"], "ns.helper")
        graph = engine.relationships().graph
        self.assertTrue(graph.has_edge(module_id("main.py"), module_id("src/json.py")))
        self.assertTrue(graph.has_edge(module_id("main.py"), module_id("src/ns/helper.py")))
        report = engine.report()
        self.assertEqual(report.metrics.nodes, 7)
        self.assertEqual(report.summary.external_imports, 2)
        self.assertEqual(sum(item.evidence.status == "ambiguous" for item in report.unresolved), 4)
        self.assertTrue(any(item.expression == "ns" and item.evidence.status == "unresolved"
                            for item in report.unresolved))
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            engine.select_module("pkg.tool")

    def test_calls_use_bindings_and_do_not_reparse(self):
        self.add("pkg/__init__.py", "")
        self.add("pkg/work.py", "def run(): pass\n")
        self.add("other.py", "def run(): pass\n")
        self.add("main.py", """
            import pkg.work
            import pkg.work as work
            from pkg import work as from_work
            from pkg.work import run as execute
            def invoke():
                work.run(); work.run()
                from_work.run()
                pkg.work.run()
                execute()
            def bad_parameter(work):
                work.run()
            def bad_assignment():
                work = object()
                work.run()
            def bad_duplicate():
                from pkg.work import run
                from other import run
                run()
            def outer():
                def inner():
                    return inner()
                return inner()
            class Worker:
                @classmethod
                def run(cls):
                    return cls.finish()
                @staticmethod
                def finish():
                    pass
            def unsafe_dispatch(callback):
                return callback[0]()
        """)
        with patch("nexus.analysis.ast_parser.ast.parse", wraps=ast.parse) as parse:
            engine = GraphEngine.from_repository(self.root)
            graph = engine.relationships("calls").graph
            report = engine.report("calls")
            engine.report("inheritance")
            engine.report("dependencies")
        self.assertEqual(parse.call_count, 4)
        by_name = {(node.path, node.label): node.id for node in graph.nodes()}
        invoke, run = by_name["main.py", "invoke"], by_name["pkg/work.py", "run"]
        self.assertEqual(len(graph.evidence(invoke, run, "CALLS")), 5)
        self.assertNotEqual(by_name["other.py", "run"], run)
        self.assertFalse(graph.has_edge(invoke, by_name["other.py", "run"]))
        self.assertTrue(graph.has_edge(by_name["main.py", "Worker.run"], by_name["main.py", "Worker.finish"]))
        self.assertIn(by_name["main.py", "outer.inner"], report.summary.direct_recursion)
        unresolved = {(graph.node(item.source).label, item.expression, item.evidence.status)
                      for item in report.unresolved}
        self.assertIn(("bad_parameter", "work.run", "unresolved"), unresolved)
        self.assertIn(("bad_assignment", "work.run", "unresolved"), unresolved)
        self.assertIn(("bad_duplicate", "run", "ambiguous"), unresolved)
        self.assertIn(("unsafe_dispatch", "<dynamic>", "dynamic"), unresolved)
        phase_two_calls = {item.caller: item.call_type for file in engine.analysis.files
                           for item in file.calls if item.callee == "work.run"}
        self.assertEqual(phase_two_calls["invoke"], "module_qualified")
        self.assertEqual(phase_two_calls["bad_parameter"], "method")
        self.assertEqual(phase_two_calls["bad_assignment"], "method")

    def test_inheritance_structure_and_legacy_analysis(self):
        self.add("base.py", "class Base: pass\nclass Secondary: pass\n")
        self.add("app.py", """
            from base import Base as Alias, Secondary
            class Child(Alias, Secondary):
                class Nested(Alias):
                    pass
            class Grandchild(Child):
                pass
            class External(object):
                pass
            class Unknown(factory()):
                pass
            class Missing(NoSuchBase):
                pass
        """)
        engine = GraphEngine.from_repository(self.root)
        report = engine.report("inheritance")
        graph = engine.relationships("inheritance").graph
        child = next(node.id for node in graph.nodes() if node.label == "Child")
        self.assertEqual({graph.node(node).label for node in graph.outgoing(child)}, {"Base", "Secondary"})
        lineage = engine.class_lineage(child)
        self.assertEqual({graph.node(node).label for node in lineage.parents}, {"Base", "Secondary"})
        self.assertEqual([graph.node(node).label for node in lineage.descendants], ["Grandchild"])
        self.assertEqual(report.summary.maximum_inheritance_depth, 2)
        self.assertEqual({item.evidence.status for item in report.unresolved}, {"dynamic", "unresolved"})
        self.assertEqual([item.qualified_name for item in report.external_bases], ["builtins.object"])
        combined = engine.report("all")
        self.assertEqual({edge.relationship for edge in combined.edges},
                         {"IMPORTS", "INHERITS_FROM", "CONTAINS", "DEFINES"})
        self.assertIn("file", {node.kind for node in combined.nodes})
        legacy = GraphEngine(AnalysisEngine().analyze(self.root))
        self.assertEqual(legacy.report().graph_type, "dependencies")
        self.assertFalse(legacy.report("inheritance").edges)

    def test_explicit_receiver_reassignment_and_module_rebinding(self):
        self.add("worker.py", "def job(): pass")
        self.add("app.py", """
            import worker as mod
            def flag():
                mod.job()
            mod.job = object
            class C:
                def method(self):
                    self = object()
                    self.finish()
                def finish(self):
                    pass
        """)
        report = GraphEngine.from_repository(self.root).report("calls")
        self.assertFalse(report.edges)
        self.assertTrue(any(item.expression == "mod.job" and item.evidence.status == "unresolved"
                            for item in report.unresolved))

    def test_dependency_queries_and_all_external_records(self):
        self.add("a.py", "import b\nimport os\n")
        self.add("b.py", "import c\n")
        self.add("c.py", "")
        engine = GraphEngine.from_repository(self.root)
        self.assertEqual(engine.direct_dependencies("a.py"), ("module:b.py",))
        self.assertEqual(engine.transitive_dependencies("c", reverse=True), ["module:b.py", "module:a.py"])
        self.assertFalse(any(node.kind == "external_module" for node in engine.report().nodes))
        self.assertIn("external:os", {node.id for node in engine.report("all").nodes})

    def test_non_package_shadow_and_external_inheritance(self):
        self.add("pkg.py", "")
        self.add("pkg/child.py", "def work(): pass")
        self.add("app.py", """
            import pkg.child
            from abc import ABC as External
            class Child(External):
                pass
        """)
        engine = GraphEngine.from_repository(self.root)
        dependencies = engine.report()
        self.assertEqual(len(dependencies.unresolved), 1)
        self.assertEqual(dependencies.unresolved[0].evidence.status, "ambiguous")
        inheritance = engine.report("inheritance")
        self.assertEqual([item.qualified_name for item in inheritance.external_bases], ["abc.ABC"])
        self.assertFalse(inheritance.edges)
