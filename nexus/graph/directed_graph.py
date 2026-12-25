"""Directed adjacency indexes with deduplicated typed edges and evidence."""
from collections.abc import Iterable, Iterator

from ..models.graph import EdgeEvidence, GraphEdge, GraphNode, Relationship


class GraphLimitError(ValueError):
    """Graph construction exceeded its configured storage budget."""


class DirectedGraph:
    """Store one logical edge per source, target and relationship."""

    def __init__(self, *, max_nodes: int | None = None, max_edges: int | None = None) -> None:
        self._nodes: dict[str, GraphNode] = {}
        self._forward: dict[str, set[str]] = {}
        self._reverse: dict[str, set[str]] = {}
        self._edges: dict[tuple[str, str], dict[Relationship, set[EdgeEvidence]]] = {}
        self._edge_count = 0
        self._max_nodes = max_nodes
        self._max_edges = max_edges

    @property
    def node_count(self) -> int:
        return len(self._nodes)

    @property
    def edge_count(self) -> int:
        return self._edge_count

    def add_node(self, node: GraphNode) -> None:
        if node.id in self._nodes:
            if self._nodes[node.id] != node:
                raise ValueError(f"Conflicting metadata for graph node {node.id!r}.")
            return
        if self._max_nodes is not None and len(self._nodes) >= self._max_nodes:
            raise GraphLimitError("Graph node limit exceeded.")
        self._nodes[node.id] = node
        self._forward[node.id] = set()
        self._reverse[node.id] = set()

    def has_node(self, node: str) -> bool:
        return node in self._nodes

    def node(self, node: str) -> GraphNode:
        return self._nodes[node]

    def add_edge(
        self, source: str, target: str, relationship: Relationship = "IMPORTS",
        evidence: EdgeEvidence | None = None,
    ) -> None:
        if not self.has_node(source) or not self.has_node(target):
            raise ValueError("Both endpoints must be added before adding an edge.")
        pair = (source, target)
        if (self._max_edges is not None and self._edge_count >= self._max_edges
                and relationship not in self._edges.get(pair, {})):
            raise GraphLimitError("Graph edge limit exceeded.")
        if pair not in self._edges:
            self._edges[pair] = {}
            self._forward[source].add(target)
            self._reverse[target].add(source)
        kinds = self._edges[pair]
        if relationship not in kinds:
            kinds[relationship] = set()
            self._edge_count += 1
        if evidence is not None:
            kinds[relationship].add(evidence)

    def has_edge(self, source: str, target: str, relationship: Relationship | None = None) -> bool:
        kinds = self._edges.get((source, target), {})
        return bool(kinds) if relationship is None else relationship in kinds

    def neighbors(self, node: str, *, reverse: bool = False) -> tuple[str, ...]:
        return tuple(sorted(self.iter_neighbors(node, reverse=reverse)))

    def iter_neighbors(self, node: str, *, reverse: bool = False) -> Iterator[str]:
        """Return an unsorted iterator for algorithms that require only membership."""
        return iter((self._reverse if reverse else self._forward)[node])

    def outgoing(self, node: str) -> tuple[str, ...]:
        return self.neighbors(node)

    def incoming(self, node: str) -> tuple[str, ...]:
        return self.neighbors(node, reverse=True)

    def in_degree(self, node: str) -> int:
        return len(self._reverse[node])

    def out_degree(self, node: str) -> int:
        return len(self._forward[node])

    def ids(self, *, ordered: bool = True) -> Iterator[str]:
        return iter(sorted(self._nodes)) if ordered else iter(self._nodes)

    def nodes(self) -> Iterator[GraphNode]:
        for node in self.ids():
            yield self._nodes[node]

    def between(self, source: str, target: str) -> Iterator[GraphEdge]:
        for kind, items in sorted(self._edges.get((source, target), {}).items()):
            yield GraphEdge(source, target, kind, tuple(sorted(items)))

    def evidence(
        self, source: str, target: str, relationship: Relationship,
    ) -> tuple[EdgeEvidence, ...]:
        return tuple(sorted(self._edges.get((source, target), {}).get(relationship, ())))

    def edges(self) -> Iterator[GraphEdge]:
        for source, target in sorted(self._edges):
            yield from self.between(source, target)

    def subgraph(self, ids: Iterable[str]) -> "DirectedGraph":
        """Copy only nodes in the requested set and their internal edges."""
        selected = set(ids)
        graph = DirectedGraph()
        for node in sorted(selected):
            graph.add_node(self.node(node))
        for source in selected:
            for target in self.iter_neighbors(source):
                if target not in selected:
                    continue
                for kind, evidence in self._edges[(source, target)].items():
                    graph.add_edge(source, target, kind)
                    graph._edges[(source, target)][kind].update(evidence)
        return graph
