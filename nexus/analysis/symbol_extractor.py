"""Walk syntax in lexical scopes and extract structural names only."""
import ast
from collections.abc import Iterator
from dataclasses import dataclass

from ..models.code_analysis import ParameterInfo, SymbolInfo, SymbolKind

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
DEFINITIONS = (*FUNCTIONS, ast.ClassDef)
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


@dataclass(frozen=True, slots=True)
class Scope:
    name: str = "<module>"
    id: str | None = None
    kind: str = "module"
    public: bool = True
    inside_function: bool = False
    parent: "Scope | None" = None
    parameters: tuple[str, ...] = ()

    def qualify(self, name: str) -> str:
        return name if self.kind == "module" else f"{self.name}.{name}"


def dotted_name(node: ast.AST) -> str | None:
    """Render a name or name-based attribute chain, with no literal content."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    return ".".join(reversed(parts))


def type_name(node: ast.AST | None, depth: int = 0) -> str | None:
    """Render common type shapes while replacing literal and dynamic expressions."""
    if node is None:
        return None
    if depth >= 12:
        return "<expression>"
    if isinstance(node, ast.Constant):
        return "None" if node.value is None else "<literal>"
    if isinstance(node, ast.Subscript):
        return f"{type_name(node.value, depth + 1)}[{type_name(node.slice, depth + 1)}]"
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return f"{type_name(node.left, depth + 1)} | {type_name(node.right, depth + 1)}"
    if isinstance(node, ast.Tuple):
        return ", ".join(type_name(item, depth + 1) or "" for item in node.elts[:32])
    return dotted_name(node) or "<expression>"


def _decorator(node: ast.expr) -> str:
    return dotted_name(node.func if isinstance(node, ast.Call) else node) or "<dynamic>"


def _parameters(args: ast.arguments) -> list[ParameterInfo]:
    groups = (
        ("positional_only", args.posonlyargs), ("positional_or_keyword", args.args),
        ("variadic_positional", [args.vararg] if args.vararg else []),
        ("keyword_only", args.kwonlyargs),
        ("variadic_keyword", [args.kwarg] if args.kwarg else []),
    )
    return [
        ParameterInfo(item.arg, kind, type_name(item.annotation))
        for kind, arguments in groups for item in arguments
    ]


def _symbol(
    node: ast.Name | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
    path: str, scope: Scope, name: str, kind: SymbolKind,
) -> SymbolInfo:
    line, end = node.lineno, node.end_lineno or node.lineno
    return SymbolInfo(
        f"{path}:{line}:{node.col_offset}:{kind}:{name}",
        name, scope.qualify(name), kind, path, scope.name, scope.id,
        line, end, node.col_offset, end - line + 1,
        public=scope.public and not name.startswith("_") and not scope.inside_function,
    )


def _definition(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
                path: str, scope: Scope) -> SymbolInfo:
    decorators = [_decorator(item) for item in node.decorator_list]
    kind: SymbolKind
    if isinstance(node, ast.ClassDef):
        kind = "class"
    elif scope.kind != "class":
        kind = "function"
    elif any(d in {"staticmethod", "builtins.staticmethod"} for d in decorators):
        kind = "static_method"
    elif any(d in {"classmethod", "builtins.classmethod"} for d in decorators):
        kind = "class_method"
    else:
        kind = "method"
    info = _symbol(node, path, scope, node.name, kind)
    info.decorators = decorators
    info.documented = ast.get_docstring(node, clean=False) is not None
    info.nested = scope.inside_function
    if isinstance(node, ast.ClassDef):
        info.bases = [type_name(base) or "<expression>" for base in node.bases]
    else:
        info.parameters = _parameters(node.args)
        info.parameter_count = len(info.parameters)
        info.returns = type_name(node.returns)
        info.is_async = isinstance(node, ast.AsyncFunctionDef)
    return info


def assignment_symbols(node: ast.AST, path: str, scope: Scope) -> Iterator[SymbolInfo]:
    """Extract simple and destructured assignment targets in module and class bodies."""
    if scope.kind not in {"module", "class"}:
        return
    if isinstance(node, ast.Assign):
        targets = list(reversed(node.targets))
    elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        targets = [node.target]
    else:
        return
    kind: SymbolKind = "attribute" if scope.kind == "class" else "variable"
    while targets:
        target = targets.pop()
        if isinstance(target, ast.Name):
            yield _symbol(target, path, scope, target.id, kind)
        elif isinstance(target, (ast.Tuple, ast.List)):
            targets.extend(reversed(target.elts))
        elif isinstance(target, ast.Starred):
            targets.append(target.value)


class SymbolExtractor:
    """Yield nodes with lexical scope and optional definition metadata."""

    def walk(self, tree: ast.Module, path: str) -> Iterator[tuple[ast.AST, Scope, SymbolInfo | None]]:
        pending: list[tuple[ast.AST, Scope]] = [(tree, Scope())]
        while pending:
            node, scope = pending.pop()
            if isinstance(node, DEFINITIONS):
                info = _definition(node, path, scope)
                yield node, scope, info
                kind = "class" if info.kind == "class" else "function"
                body_scope = Scope(info.qualified_name, info.id, kind, info.public,
                                   scope.inside_function or kind == "function", scope)
                pending.extend((child, body_scope) for child in reversed(node.body))
                header = [
                    child for field, value in ast.iter_fields(node) if field != "body"
                    for child in (value if isinstance(value, list) else [value])
                    if isinstance(child, ast.AST)
                ]
                pending.extend((child, scope) for child in reversed(header))
                continue
            yield node, scope, None
            if isinstance(node, (ast.Lambda, *COMPREHENSIONS)):
                label = "lambda" if isinstance(node, ast.Lambda) else "comprehension"
                name = f"<{label}@{node.lineno}:{node.col_offset}>"
                inner = Scope(scope.qualify(name), f"{path}:{node.lineno}:{node.col_offset}:{label}",
                              label, False, True, scope)
                if isinstance(node, ast.Lambda):
                    inner = Scope(inner.name, inner.id, inner.kind, False, True, scope,
                                  tuple(item.name for item in _parameters(node.args)))
                    pending.extend(((node.body, inner), (node.args, scope)))
                else:
                    # The first iterable evaluates in the enclosing scope.
                    first, *rest = node.generators
                    values = [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]
                    children = [first.target, *first.ifs, *rest, *values]
                    pending.extend((child, inner) for child in reversed(children))
                    pending.append((first.iter, scope))
            else:
                pending.extend((child, scope) for child in reversed(list(ast.iter_child_nodes(node))))
