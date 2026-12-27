"""Iterative breadth-first and depth-first traversal of directed graphs."""
from collections import deque
from collections.abc import Iterable, Iterator, Set

from ..models.graph import DepthFirstResult, TraversalResult
from .directed_graph import DirectedGraph


def bfs(
    graph: DirectedGraph, start: str, *, reverse: bool = False,
    max_depth: int | None = None, stop: str | None = None,
    allowed: Set[str] | None = None,
) -> TraversalResult:
    """Visit nodes in distance order and remember one shortest predecessor."""
    if not graph.has_node(start):
        raise ValueError(f"Unknown graph node {start!r}.")
    if max_depth is not None and max_depth < 0:
        raise ValueError("Maximum depth must be nonnegative.")
    if stop is not None and not graph.has_node(stop):
        raise ValueError(f"Unknown graph node {stop!r}.")
    queue = deque([start])
    result = TraversalResult([], {start: 0}, {start: None})
    while queue:
        node = queue.popleft()
        result.order.append(node)
        if node == stop:
            break
        depth = result.distance[node]
        if max_depth is not None and depth >= max_depth:
            continue
        for neighbor in graph.neighbors(node, reverse=reverse):
            if neighbor in result.parent or (allowed is not None and neighbor not in allowed):
                continue
            result.parent[neighbor] = node
            result.distance[neighbor] = depth + 1
            queue.append(neighbor)
    return result


def dfs(
    graph: DirectedGraph, starts: Iterable[str] | None = None, *,
    reverse: bool = False, ordered: bool = True,
) -> DepthFirstResult:
    """Record discovery and finish order for a deterministic DFS forest."""
    roots = graph.ids(ordered=ordered) if starts is None else starts
    result = DepthFirstResult([], [])
    visited: set[str] = set()

    def neighbors(node: str) -> Iterator[str]:
        if ordered:
            return iter(graph.neighbors(node, reverse=reverse))
        return graph.iter_neighbors(node, reverse=reverse)

    for root in roots:
        if not graph.has_node(root):
            raise ValueError(f"Unknown graph node {root!r}.")
        if root in visited:
            continue
        visited.add(root)
        result.discovered.append(root)
        stack = [(root, neighbors(root))]
        while stack:
            vertex, adjacent = stack[-1]
            candidate = next(adjacent, None)
            if candidate is None:
                result.finished.append(vertex)
                stack.pop()
            elif candidate not in visited:
                visited.add(candidate)
                result.discovered.append(candidate)
                stack.append((candidate, neighbors(candidate)))
    return result
