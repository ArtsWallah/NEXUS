"""Collect name blockers from the existing AST walk for cautious resolution."""
import ast

from ..models.code_analysis import BindingFacts
from .symbol_extractor import Scope, dotted_name


def record_bindings(facts: BindingFacts, node: ast.AST, scope: Scope) -> None:
    scope_id = scope.id
    if scope_id is not None and scope_id not in facts.parents:
        facts.parents[scope_id] = (scope.parent.id if scope.parent else None, scope.kind)
        if scope.parameters:
            facts.blockers.setdefault(scope_id, set()).update(scope.parameters)

    names: list[str] = []
    if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
        names.append(node.id)
    elif isinstance(node, ast.Attribute) and isinstance(node.ctx, (ast.Store, ast.Del)):
        name = dotted_name(node)
        if name:
            facts.mutations.add(name)
    elif isinstance(node, (ast.Global, ast.Nonlocal)):
        names.extend(node.names)
        if isinstance(node, ast.Global):
            facts.blockers.setdefault(None, set()).update(node.names)
        elif scope.parent is not None:
            parent = scope.parent
            while parent.parent is not None:
                if parent.kind == "function":
                    facts.blockers.setdefault(parent.id, set()).update(node.names)
                parent = parent.parent
    elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
        names.append(node.name)
    elif isinstance(node, ast.MatchMapping) and node.rest:
        names.append(node.rest)
    elif isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
        owner = scope
        while owner.kind == "comprehension" and owner.parent is not None:
            owner = owner.parent
        facts.blockers.setdefault(owner.id, set()).add(node.target.id)
    if names:
        facts.blockers.setdefault(scope_id, set()).update(names)
