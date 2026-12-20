"""NEXUS cyclomatic complexity and statement nesting approximation."""
import ast

from ..models.code_analysis import ComplexityMetrics
from .symbol_extractor import DEFINITIONS

BANDS = ("Low", "Moderate", "High", "Very High")
_BLOCKS = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith,
           ast.Try, ast.Match)
_DECISIONS = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)


def _irrefutable(pattern: ast.pattern) -> bool:
    pending = [pattern]
    while pending:
        item = pending.pop()
        if isinstance(item, ast.MatchAs):
            if item.pattern is None:
                return True
            pending.append(item.pattern)
        elif isinstance(item, ast.MatchOr):
            pending.extend(item.patterns)
    return False


class ComplexityAnalyzer:
    """Measure an individual named function without traversing nested definitions."""

    def measure(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef, bands: tuple[int, int, int],
    ) -> ComplexityMetrics:
        score, maximum = 1, 0
        pending: list[tuple[ast.AST, int]] = [(statement, 0) for statement in node.body]
        while pending:
            child, depth = pending.pop()
            if isinstance(child, (*DEFINITIONS, ast.Lambda)):
                continue
            if isinstance(child, _DECISIONS):
                score += 1
            elif isinstance(child, ast.BoolOp):
                score += len(child.values) - 1
            elif isinstance(child, ast.comprehension):
                score += 1 + len(child.ifs)
            elif isinstance(child, ast.match_case):
                score += int(not _irrefutable(child.pattern)) + int(child.guard is not None)

            if isinstance(child, _BLOCKS):
                block_depth = depth + 1
                maximum = max(maximum, block_depth)
                for field, value in ast.iter_fields(child):
                    if field not in {"body", "orelse", "finalbody", "handlers", "cases"}:
                        nodes = value if isinstance(value, list) else [value]
                        pending.extend((part, depth) for part in nodes if isinstance(part, ast.AST))
                        continue
                    for part in value:
                        is_elif = (isinstance(child, ast.If) and field == "orelse"
                                   and isinstance(part, ast.If)
                                   and part.col_offset == child.col_offset)
                        pending.append((part, depth if is_elif else block_depth))
            else:
                pending.extend((part, depth) for part in ast.iter_child_nodes(child))

        return ComplexityMetrics(score, BANDS[sum(score > limit for limit in bands)], maximum)
