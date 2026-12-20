"""Generate actionable maintainability indicators from static syntax."""
import ast
from collections.abc import Iterator

from ..models.code_analysis import QualityFinding, SymbolInfo
from .config import AnalysisConfig
from .symbol_extractor import Scope, dotted_name


class QualityAnalyzer:
    """Check thresholds, definition bodies and selected statement patterns."""

    def __init__(self, config: AnalysisConfig, path: str) -> None:
        self.config = config
        self.path = path
        self.seen_imports: dict[str | None, set[tuple]] = {}

    def _finding(
        self, rule: str, category: str, severity: str, line: int, name: str,
        symbol_id: str | None, explanation: str, suggestion: str,
    ) -> QualityFinding:
        return QualityFinding(rule, category, severity, self.path, line, name,
                              symbol_id, explanation, suggestion)

    def file(self, physical_lines: int) -> Iterator[QualityFinding]:
        if physical_lines > self.config.file_lines:
            yield self._finding(
                "large-file", "size", "LOW", 1, "<module>", None,
                f"File has {physical_lines} lines, exceeding the limit of {self.config.file_lines}.",
                "Consider separating independent responsibilities into modules.",
            )

    def definition(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, info: SymbolInfo,
    ) -> Iterator[QualityFinding]:
        def finding(rule: str, category: str, severity: str, message: str,
                    suggestion: str) -> QualityFinding:
            return self._finding(rule, category, severity, info.line,
                                 info.qualified_name, info.id, message, suggestion)

        if info.public and not info.documented:
            kind = "class" if isinstance(node, ast.ClassDef) else "function"
            yield finding(f"missing-{kind}-docstring", "documentation", "INFO",
                          f"Public {kind} has no docstring.",
                          "Describe its purpose and any important contract.")
        if isinstance(node, ast.ClassDef):
            return

        metrics = info.complexity
        checks = [
            ("long-function", "size", "LOW", "physical lines",
             info.physical_lines, self.config.function_lines, "Extract a cohesive helper."),
            ("many-parameters", "interface", "LOW", "parameters",
             info.parameter_count, self.config.parameters, "Group related inputs if they form a concept."),
        ]
        if metrics is not None:
            checks.extend([
                ("deep-nesting", "complexity", "MEDIUM", "nesting levels",
                 metrics.nesting, self.config.nesting, "Consider guard clauses or a helper."),
                ("high-complexity", "complexity", "HIGH", "complexity points",
                 metrics.score, self.config.quality_complexity, "Separate decisions with distinct responsibilities."),
            ])
        for rule, category, severity, unit, value, limit, suggestion in checks:
            if value is not None and value > limit:
                yield finding(rule, category, severity,
                              f"Measured {value} {unit}, exceeding the limit of {limit}.", suggestion)

        body = node.body[1:] if info.documented else node.body
        if all(
            isinstance(statement, ast.Pass)
            or (isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant)
                and statement.value.value is Ellipsis)
            for statement in body
        ):
            yield finding("empty-function", "implementation", "LOW", "Body only contains placeholders.",
                          "Implement the behavior or document why it is a stub.")
        if any(isinstance(default, (ast.List, ast.Dict, ast.Set))
               for default in (*node.args.defaults, *node.args.kw_defaults)):
            yield finding("mutable-default", "interface", "HIGH", "A default is a mutable literal.",
                          "Use a sentinel and construct the collection inside the function.")

    def statement(self, node: ast.AST, scope: Scope) -> Iterator[QualityFinding]:
        rule: tuple[str, str, str, str, str] | None = None
        if isinstance(node, ast.ExceptHandler):
            if node.type is None:
                rule = ("bare-except", "exceptions", "HIGH", "Handler catches every exception.",
                        "Catch the exceptions this handler can recover from.")
            else:
                targets = node.type.elts if isinstance(node.type, ast.Tuple) else [node.type]
                if any(dotted_name(item) in {"Exception", "BaseException",
                                             "builtins.Exception", "builtins.BaseException"}
                       for item in targets):
                    rule = ("broad-except", "exceptions", "MEDIUM",
                            "Handler names a broad exception class.",
                            "Handle expected failure types explicitly where practical.")
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            prefix = (node.level, node.module) if isinstance(node, ast.ImportFrom) else ()
            signature = (prefix, frozenset((item.name, item.asname) for item in node.names))
            seen = self.seen_imports.setdefault(scope.id, set())
            if signature in seen:
                rule = ("duplicate-import", "imports", "LOW",
                        "Identical import statement appeared earlier in this scope.",
                        "Review whether both imports are needed along different paths.")
            seen.add(signature)
        if rule:
            code, category, severity, explanation, suggestion = rule
            yield self._finding(code, category, severity, node.lineno,
                                scope.name, scope.id, explanation, suggestion)
