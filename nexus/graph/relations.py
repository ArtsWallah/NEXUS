"""Project Phase 2 records into dependency, call and inheritance edges."""
import builtins
from dataclasses import dataclass, field

from ..models.code_analysis import METHOD_KINDS, FileAnalysis
from ..models.graph import (
    EdgeEvidence, ExternalBase, ExternalDependency, GraphNode, Relationship, UnresolvedRelationship,
)
from .directed_graph import DirectedGraph
from .module_resolver import Lookup, ModuleResolver


def module_id(path: str) -> str:
    return "module:" + path


def _module_node(graph: DirectedGraph, resolver: ModuleResolver, path: str) -> str:
    node = module_id(path)
    graph.add_node(GraphNode(node, resolver.file_to_module.get(path, path), "module", path))
    return node


def _symbol_node(graph: DirectedGraph, resolver: ModuleResolver, identifier: str) -> str:
    symbol = resolver.symbols[identifier]
    kind = "method" if symbol.kind in METHOD_KINDS else "class" if symbol.kind == "class" else "function"
    graph.add_node(GraphNode(identifier, symbol.qualified_name, kind, symbol.path, symbol.line))
    return identifier


@dataclass(slots=True)
class Relationships:
    graph: DirectedGraph = field(default_factory=DirectedGraph)
    unresolved: list[UnresolvedRelationship] = field(default_factory=list)
    external: list[ExternalDependency] = field(default_factory=list)
    external_bases: list[ExternalBase] = field(default_factory=list)

    def miss(
        self, source: str, relationship: Relationship, expression: str,
        lookup: Lookup, path: str, line: int, column: int = 0,
    ) -> None:
        status = lookup.status if lookup.status in {"ambiguous", "dynamic"} else "unresolved"
        candidates = (*lookup.candidates, *(module_id(item) for item in lookup.paths))
        evidence = EdgeEvidence(path, line, status, lookup.explanation, column, expression)
        self.unresolved.append(UnresolvedRelationship(
            source, relationship, expression, evidence, tuple(sorted(set(candidates))),
        ))


def dependencies(resolver: ModuleResolver, result: Relationships, *, external_nodes: bool) -> None:
    graph = result.graph
    for path in resolver.files:
        _module_node(graph, resolver, path)
    for file in resolver.files.values():
        source = module_id(file.path)
        for item in file.imports:
            lookup = resolver.import_target(item)
            expression = "." * item.level + (item.module or "")
            if item.symbol:
                expression = f"{expression} import {item.symbol}"
            if item.alias:
                expression += f" as {item.alias}"
            evidence = EdgeEvidence(file.path, item.line, lookup.status, lookup.explanation,
                                    item.column, expression)
            if len(lookup.paths) == 1 and lookup.status in {"resolved", "inferred"}:
                graph.add_edge(source, module_id(lookup.paths[0]), "IMPORTS", evidence)
            elif item.classification in {"standard_library", "probable_third_party"} and item.absolute_module:
                external = EdgeEvidence(
                    file.path, item.line, "inferred",
                    "Outside the discovered local module inventory.", item.column, expression,
                )
                name = item.absolute_module
                result.external.append(ExternalDependency(source, name, item.classification, external))
                if external_nodes:
                    target = "external:" + name
                    graph.add_node(GraphNode(target, name, "external_module"))
                    graph.add_edge(source, target, "IMPORTS", external)
            else:
                result.miss(source, "IMPORTS", expression, lookup, file.path, item.line, item.column)


def _caller(
    resolver: ModuleResolver, file: FileAnalysis, scope: str | None, graph: DirectedGraph,
) -> str:
    while scope is not None:
        if scope in resolver.symbols:
            return _symbol_node(graph, resolver, scope)
        scope = file.bindings.parents.get(scope, (None, ""))[0] if file.bindings else None
    return _module_node(graph, resolver, file.path)


def calls(resolver: ModuleResolver, result: Relationships) -> None:
    graph = result.graph
    callable_kinds = METHOD_KINDS | {"function"}
    for symbol in resolver.symbols.values():
        if symbol.kind in callable_kinds:
            _symbol_node(graph, resolver, symbol.id)
    for file in resolver.files.values():
        for item in file.calls:
            source = _caller(resolver, file, item.caller_id, graph)
            caller = resolver.symbols.get(item.caller_id or "")
            callee = item.callee
            if callee is None:
                lookup = Lookup("dynamic", "Call expression has no static name.")
            elif caller is not None and callee.startswith(("self.", "cls.")):
                lookup = resolver.receiver_method(file, caller, callee)
            else:
                lookup = resolver.resolve_expression(
                    file, item.caller_id, callee, item.line, item.column,
                )
            target = lookup.symbol
            simple_decorators = {"staticmethod", "classmethod", "builtins.staticmethod", "builtins.classmethod"}
            if (target is not None and target.kind in callable_kinds
                    and all(decorator in simple_decorators for decorator in target.decorators)):
                explanation = lookup.explanation
                if callee and callee.startswith(("self.", "cls.")):
                    explanation = "Method found on the enclosing class. Runtime dispatch may differ."
                graph.add_edge(source, target.id, "CALLS", EdgeEvidence(
                    file.path, item.line, "inferred", explanation, item.column, callee or "",
                ))
            else:
                if target is not None:
                    lookup = Lookup("unresolved", "Target is not an ordinary function or method declaration.")
                result.miss(source, "CALLS", callee or "<dynamic>", lookup,
                            file.path, item.line, item.column)


def inheritance(resolver: ModuleResolver, result: Relationships) -> None:
    graph = result.graph
    classes = [item for item in resolver.symbols.values() if item.kind == "class"]
    for symbol in classes:
        _symbol_node(graph, resolver, symbol.id)
    for symbol in classes:
        for base in symbol.bases:
            expression = base.partition("[")[0]
            file = resolver.files[symbol.path]
            if not all(part.isidentifier() for part in expression.split(".")):
                lookup = Lookup("dynamic", "Base expression is not a static name.")
            else:
                lookup = resolver.resolve_expression(
                    file, symbol.parent_id, expression, symbol.line, symbol.column,
                )
            if lookup.symbol is not None and lookup.symbol.kind == "class":
                graph.add_edge(symbol.id, lookup.symbol.id, "INHERITS_FROM", EdgeEvidence(
                    symbol.path, symbol.line, "inferred", lookup.explanation, symbol.column, base,
                ))
            else:
                external = lookup.external
                if (lookup.symbol is None and expression.isidentifier()
                        and isinstance(getattr(builtins, expression, None), type)
                        and lookup.explanation == "No matching declaration was found in the visible scopes."):
                    external = f"builtins.{expression}"
                if external is not None:
                    result.external_bases.append(ExternalBase(
                        symbol.id, external, EdgeEvidence(
                            symbol.path, symbol.line, "inferred",
                            "Base expression refers to a name outside the local source index.",
                            symbol.column, base,
                        ),
                    ))
                else:
                    result.miss(symbol.id, "INHERITS_FROM", base, lookup,
                                symbol.path, symbol.line, symbol.column)


def structure(resolver: ModuleResolver, result: Relationships) -> None:
    graph = result.graph
    for file in resolver.files.values():
        physical = "file:" + file.path
        module = module_id(file.path)
        graph.add_node(GraphNode(physical, file.path, "file", file.path))
        graph.add_edge(module, physical, "CONTAINS", EdgeEvidence(file.path, 1))
        for item in file.symbols:
            if item.kind in {"variable", "attribute"}:
                continue
            _symbol_node(graph, resolver, item.id)
            owner = item.parent_id if item.parent_id in resolver.symbols else module
            if owner != module:
                _symbol_node(graph, resolver, owner)
            graph.add_edge(owner, item.id, "DEFINES", EdgeEvidence(file.path, item.line,
                                                                  column=item.column))
