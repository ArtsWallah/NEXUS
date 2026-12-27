"""Iterative Kosaraju components and dependency-first Kahn ordering."""
from heapq import heapify, heappop, heappush

from ..models.graph import CycleComponent, TopologicalResult
from .directed_graph import DirectedGraph
from .traversal import bfs, dfs


def strongly_connected(graph: DirectedGraph) -> list[list[str]]:
    """Partition vertices with two linear passes, then sort results for display."""
    finished = dfs(graph, ordered=False).finished
    visited: set[str] = set()
    components = []
    for root in reversed(finished):
        if root in visited:
            continue
        visited.add(root)
        stack = [root]
        component = []
        while stack:
            node = stack.pop()
            component.append(node)
            for neighbor in graph.iter_neighbors(node, reverse=True):
                if neighbor not in visited:
                    visited.add(neighbor)
                    stack.append(neighbor)
        components.append(sorted(component))
    return sorted(components)


def cycles(
    graph: DirectedGraph, components: list[list[str]] | None = None,
) -> list[CycleComponent]:
    """Return one real representative loop per cyclic component."""
    found = []
    if components is None:
        components = strongly_connected(graph)
    for members in components:
        start = members[0]
        if len(members) == 1:
            if not graph.has_edge(start, start):
                continue
            path = [start, start]
        else:
            allowed = set(members)
            second = next(node for node in graph.outgoing(start) if node != start and node in allowed)
            back = bfs(graph, second, stop=start, allowed=allowed).path_to(start)
            if back is None:
                raise ValueError("Vertices do not form a strongly connected component.")
            path = [start, *back]
        evidence = [edge for a, b in zip(path, path[1:]) for edge in graph.between(a, b)]
        found.append(CycleComponent(members, path, evidence))
    return found


def dependency_order(graph: DirectedGraph) -> TopologicalResult:
    """Return prerequisites first for importer -> imported edges."""
    remaining = {node: graph.out_degree(node) for node in graph.ids(ordered=False)}
    ready = [node for node, outgoing in remaining.items() if outgoing == 0]
    heapify(ready)
    order = []
    while ready:
        node = heappop(ready)
        order.append(node)
        for dependent in graph.iter_neighbors(node, reverse=True):
            remaining[dependent] -= 1
            if remaining[dependent] == 0:
                heappush(ready, dependent)
    blocked = sorted(node for node, count in remaining.items() if count)
    return TopologicalResult(not blocked, order, blocked)


def maximum_inheritance_depth(graph: DirectedGraph) -> int | None:
    """Longest child-to-ancestor edge count, unavailable for cycles or no classes."""
    order = dependency_order(graph)
    if not order.complete or not order.order:
        return None
    depths: dict[str, int] = {}
    for node in order.order:
        depths[node] = max((1 + depths[parent] for parent in graph.iter_neighbors(node)), default=0)
    return max(depths.values())
