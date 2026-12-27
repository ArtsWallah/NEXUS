"""Extract syntactic call sites with explicitly unresolved runtime targets."""
import ast

from ..models.code_analysis import CallInfo
from .symbol_extractor import Scope, dotted_name


class CallExtractor:
    """Describe callee syntax without guessing runtime identities."""

    def extract(self, node: ast.Call, path: str, scope: Scope) -> CallInfo:
        callee = dotted_name(node.func)
        if isinstance(node.func, ast.Name):
            kind = "direct"
        elif isinstance(node.func, ast.Attribute) and callee is not None:
            kind = "method"
        else:
            kind = "dynamic"
        return CallInfo(scope.name, scope.id, callee, path, node.lineno, kind,
                        "unresolved" if callee is not None else "dynamic", node.col_offset)

    @staticmethod
    def classify_module_calls(
        calls: list[CallInfo], imports_by_scope: dict[str | None, set[str]],
        scopes: dict[str, Scope], blocked: dict[str | None, set[str]],
    ) -> None:
        for call in calls:
            if call.call_type != "method" or call.callee is None:
                continue
            root = call.callee.partition(".")[0]
            scope = scopes.get(call.caller_id) if call.caller_id is not None else None
            origin = scope
            while True:
                if scope is None or scope is origin or scope.kind != "class":
                    scope_id = scope.id if scope is not None else None
                    blockers = blocked.get(scope_id)
                    if blockers and (root in blockers or "*" in blockers):
                        break
                    if root in imports_by_scope.get(scope_id, ()):
                        call.call_type = "module_qualified"
                        break
                if scope is None:
                    break
                scope = scope.parent
