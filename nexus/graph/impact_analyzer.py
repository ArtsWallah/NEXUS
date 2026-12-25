"""Compute potential change impact through reverse dependency traversal."""
from ..models.graph import ImpactResult, PathResult
from .directed_graph import DirectedGraph
from .traversal import bfs


class ImpactAnalyzer:
    def analyze(
        self, graph: DirectedGraph, changed: str, *, max_depth: int | None = None,
        unresolved_imports: int = 0,
    ) -> ImpactResult:
        walk = bfs(graph, changed, reverse=True, max_depth=max_depth)
        distances = {node: distance for node, distance in walk.distance.items() if node != changed}
        eligible = graph.node_count
        return ImpactResult(
            changed, [node for node, distance in distances.items() if distance == 1],
            [node for node, distance in distances.items() if distance > 1],
            distances, walk.parent, len(distances), eligible,
            100 * len(distances) / eligible if eligible else None,
            max_depth, unresolved_imports,
        )


def shortest_path(
    graph: DirectedGraph, source: str, target: str, *, reverse: bool = False,
    max_depth: int | None = None,
) -> PathResult:
    walk = bfs(graph, source, reverse=reverse, stop=target, max_depth=max_depth)
    path = walk.path_to(target)
    evidence = []
    if path:
        for a, b in zip(path, path[1:]):
            evidence.extend(graph.between(b, a) if reverse else graph.between(a, b))
    return PathResult(source, target, reverse, path, walk.distance.get(target), evidence)
