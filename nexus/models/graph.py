"""Structured facts, uncertainty and results for the graph report schema."""
from dataclasses import dataclass, field
from typing import Literal

NodeKind = Literal["module", "file", "class", "function", "method", "external_module"]
Relationship = Literal["IMPORTS", "CALLS", "INHERITS_FROM", "DEFINES", "CONTAINS"]
Resolution = Literal["resolved", "inferred", "ambiguous", "unresolved", "dynamic"]


@dataclass(frozen=True, slots=True)
class GraphNode:
    id: str
    label: str
    kind: NodeKind = "module"
    path: str | None = None
    line: int | None = None


@dataclass(frozen=True, slots=True, order=True)
class EdgeEvidence:
    path: str
    line: int
    status: Resolution = "resolved"
    explanation: str = ""
    column: int = 0
    expression: str = ""


@dataclass(frozen=True, slots=True)
class GraphEdge:
    source: str
    target: str
    relationship: Relationship
    evidence: tuple[EdgeEvidence, ...]


@dataclass(frozen=True, slots=True)
class UnresolvedRelationship:
    source: str
    relationship: Relationship
    expression: str
    evidence: EdgeEvidence
    candidates: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ExternalDependency:
    source: str
    module: str
    classification: str
    evidence: EdgeEvidence


@dataclass(frozen=True, slots=True)
class ExternalBase:
    source: str
    qualified_name: str
    evidence: EdgeEvidence


@dataclass(slots=True)
class TraversalResult:
    order: list[str]
    distance: dict[str, int]
    parent: dict[str, str | None]

    def path_to(self, target: str) -> list[str] | None:
        if target not in self.parent:
            return None
        path = []
        node: str | None = target
        while node is not None:
            path.append(node)
            node = self.parent[node]
        path.reverse()
        return path


@dataclass(slots=True)
class DepthFirstResult:
    discovered: list[str]
    finished: list[str]


@dataclass(slots=True)
class CycleComponent:
    members: list[str]
    path: list[str]
    evidence: list[GraphEdge]
    suggestion: str = "Review initialization order or move shared definitions to a separate module."


@dataclass(slots=True)
class TopologicalResult:
    complete: bool
    order: list[str]
    blocked: list[str]


@dataclass(slots=True)
class ImpactResult:
    changed: str
    direct: list[str]
    indirect: list[str]
    distances: dict[str, int]
    predecessors: dict[str, str | None]
    total: int
    eligible_modules: int
    percent_affected: float | None
    depth_limit: int | None
    unresolved_imports: int

    def path_to(self, dependent: str) -> list[str] | None:
        """Return the dependency chain in importer-to-imported order."""
        if dependent not in self.distances:
            return None
        path = TraversalResult([], self.distances, self.predecessors).path_to(dependent)
        if path is not None:
            path.reverse()
        return path


@dataclass(slots=True)
class PathResult:
    source: str
    target: str
    reverse: bool
    path: list[str] | None
    distance: int | None
    evidence: list[GraphEdge]


@dataclass(slots=True)
class GraphMetrics:
    nodes: int
    edges: int
    density: float
    average_degree: float
    maximum_degree: int
    indegrees: dict[str, int]
    outdegrees: dict[str, int]
    weak_components: int
    strong_components: int
    isolated: list[str]


@dataclass(slots=True)
class GraphSummary:
    internal_edges: int
    external_imports: int
    external_bases: int
    unresolved: int
    resolution_coverage_percent: float | None
    most_referenced: list[str]
    most_outgoing: list[str]
    most_imported: list[str]
    import_sites: dict[str, int]
    static_references: dict[str, int]
    unreferenced: list[str]
    direct_recursion: list[str]
    mutual_recursion: list[list[str]]
    maximum_inheritance_depth: int | None


@dataclass(slots=True)
class ClassLineage:
    parents: list[str]
    children: list[str]
    ancestors: list[str]
    descendants: list[str]


@dataclass(slots=True)
class GraphWarning:
    path: str
    code: str
    message: str
    line: int | None = None


@dataclass(slots=True)
class GraphResult:
    repository_name: str
    graph_type: str
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    summary: GraphSummary
    metrics: GraphMetrics
    cycles: list[CycleComponent]
    unresolved: list[UnresolvedRelationship]
    external_dependencies: list[ExternalDependency]
    external_bases: list[ExternalBase]
    warnings: list[GraphWarning]
    topological: TopologicalResult | None = None


@dataclass(slots=True)
class ImpactReport:
    repository_name: str
    impact: ImpactResult
    warnings: list[GraphWarning] = field(default_factory=list)


@dataclass(slots=True)
class PathReport:
    repository_name: str
    shortest_path: PathResult
    warnings: list[GraphWarning] = field(default_factory=list)
