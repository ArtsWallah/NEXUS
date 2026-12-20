"""Validate the documented complexity formula and every quality rule."""
import ast
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
import unittest

from nexus.analysis.complexity_analyzer import ComplexityAnalyzer
from nexus.analysis.config import AnalysisConfig
from nexus.analysis.engine import AnalysisEngine


class ComplexityTests(unittest.TestCase):
    def test_manual_formula(self):
        node = ast.parse(dedent("""
            async def inspect(items, flag):
                if flag and items or ready():
                    async for item in items:
                        if item:
                            break
                elif flag:
                    pass
                else:
                    pass
                values = [i if i else 0 for i in items if i and flag]
                try:
                    while flag:
                        break
                except ValueError:
                    pass
                finally:
                    cleanup()
                match values:
                    case [first] if first:
                        pass
                    case _:
                        pass
                def nested():
                    if flag:
                        return 1
                return 0
        """)).body[0]
        analyzer = ComplexityAnalyzer()
        metrics = analyzer.measure(node, (5, 10, 20))
        self.assertEqual((metrics.score, metrics.nesting, metrics.band), (15, 3, "High"))
        self.assertEqual(analyzer.measure(node, (2, 4, 8)).band, "Very High")
        self.assertEqual(analyzer.measure(node.body[-2], (5, 10, 20)).score, 2)

    def test_elif_and_else_if_have_distinct_depths(self):
        analyzer = ComplexityAnalyzer()
        for source, depth in (
            ("def f():\n if a: pass\n elif b: pass", 1),
            ("def f():\n if a: pass\n else:\n  if b: pass", 2),
        ):
            node = ast.parse(source).body[0]
            result = analyzer.measure(node, (5, 10, 20))
            self.assertEqual((result.score, result.nesting), (3, depth))

    def test_match_guard_and_multiple_comprehension_generators(self):
        node = ast.parse(dedent("""
            def f(data):
                match data:
                    case capture if capture:
                        return [(x, y) for x in data for y in x if y]
                    case _:
                        return ()
        """)).body[0]
        self.assertEqual(ComplexityAnalyzer().measure(node, (5, 10, 20)).score, 5)


class QualityTests(unittest.TestCase):
    def analyze(self, text: str, config: AnalysisConfig):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "rules.py").write_text(dedent(text).lstrip("\n"), encoding="utf-8")
            return AnalysisEngine(config).analyze(root)

    def test_all_quality_rules_and_scope(self):
        result = self.analyze("""
            import os, sys
            import sys, os
            class Public:
                pass
            def messy(a, b, c, things={}):
                import os
                try:
                    if a and b:
                        for item in c:
                            output(item)
                except (ValueError, Exception):
                    pass
                except:
                    pass
            def _stub():
                ...
        """, AnalysisConfig(function_lines=5, parameters=2, nesting=1,
                            quality_complexity=2, file_lines=10))
        findings = result.files[0].findings
        self.assertEqual({item.rule for item in findings}, {
            "large-file", "long-function", "many-parameters", "deep-nesting",
            "high-complexity", "missing-function-docstring", "missing-class-docstring",
            "broad-except", "bare-except", "empty-function", "mutable-default",
            "duplicate-import",
        })
        self.assertEqual(sum(item.rule == "duplicate-import" for item in findings), 1)
        self.assertEqual(result.summary.functions_requiring_review, 2)
        self.assertTrue(all(item.suggestion and item.line > 0 for item in findings))

    def test_thresholds_are_strict_and_no_functions_are_unavailable(self):
        result = self.analyze("def f(a):\n    return a\n", AnalysisConfig(
            function_lines=2, parameters=1, nesting=0, quality_complexity=1, file_lines=2,
        ))
        self.assertEqual([item.rule for item in result.files[0].findings], ["missing-function-docstring"])
        empty = self.analyze("", AnalysisConfig())
        self.assertIsNone(empty.summary.average_complexity)
        self.assertIsNone(empty.summary.max_complexity)
        self.assertIsNone(empty.summary.max_nesting)
