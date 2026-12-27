"""Connectivity and degree measures for a directed graph."""
from ..models.graph import GraphMetrics
from .cycle_detector import strongly_connected
from .directed_graph import DirectedGraph


def measure(graph: DirectedGraph, components: list[list[str]] | None = None) -> GraphMetrics:
    indegrees = {}
    outdegrees = {}
    isolated = []
    visited: set[str] = set()
    weak = non_loop_pairs = degree_sum = maximum = 0
    for node in graph.ids():
        incoming, outgoing = graph.in_degree(node), graph.out_degree(node)
        indegrees[node], outdegrees[node] = incoming, outgoing
        non_loop_pairs += outgoing - graph.has_edge(node, node)
        degree_sum += incoming + outgoing
        maximum = max(maximum, incoming + outgoing)
        if not incoming and not outgoing:
            isolated.append(node)
        if node in visited:
            continue
        weak += 1
        visited.add(node)
        pending = [node]
        while pending:
            vertex = pending.pop()
            for reverse in (False, True):
                for neighbor in graph.iter_neighbors(vertex, reverse=reverse):
                    if neighbor not in visited:
                        visited.add(neighbor)
                        pending.append(neighbor)
    n = graph.node_count
    return GraphMetrics(
        n, graph.edge_count, non_loop_pairs / (n * (n - 1)) if n > 1 else 0.0,
        degree_sum / n if n else 0.0, maximum,
        indegrees, outdegrees, weak,
        len(strongly_connected(graph) if components is None else components), isolated,
    )
