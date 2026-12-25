"""Build graphs once from analysis records and expose dependency queries."""
from collections import Counter
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

from ..analysis.config import AnalysisConfig
from ..analysis.engine import AnalysisEngine
from ..models.code_analysis import AnalysisResult
from ..models.graph import ClassLineage, GraphResult, GraphSummary, GraphWarning
from .cycle_detector import cycles, dependency_order, maximum_inheritance_depth, strongly_connected
from .directed_graph import DirectedGraph
from .metrics import measure
from .module_resolver import ModuleResolver
from .relations import Relationships, calls, dependencies, inheritance, structure
from .traversal import bfs

GRAPH_TYPES = ("dependencies", "calls", "inheritance", "all")


class GraphEngine:
    """Reuse one Python analysis and its module index for each graph projection."""

    def __init__(
        self, analysis: AnalysisResult, *, max_nodes: int | None = None,
        max_edges: int | None = None,
    ) -> None:
        self.analysis = analysis
        self.resolver = ModuleResolver(analysis)
        self._graphs: dict[str, Relationships] = {}
        self._max_nodes = max_nodes
        self._max_edges = max_edges
        self.warnings = [
            GraphWarning(item.path, item.code, item.message, item.line)
            for item in analysis.warnings
        ]

    @classmethod
    def from_repository(
        cls, root: str | Path, *, exclusions: Iterable[str] = (),
        excluded_file: Path | None = None,
    ) -> "GraphEngine":
        analysis = AnalysisEngine(
            AnalysisConfig(measure_complexity=False), exclusions=exclusions,
        ).analyze(root, collect_bindings=True, excluded_file=excluded_file)
        return cls(analysis)

    def relationships(self, graph_type: str = "dependencies") -> Relationships:
        if graph_type not in GRAPH_TYPES:
            raise ValueError(f"Unknown graph type {graph_type!r}.")
        if graph_type not in self._graphs:
            result = Relationships(DirectedGraph(max_nodes=self._max_nodes, max_edges=self._max_edges))
            if graph_type in {"dependencies", "all"}:
                dependencies(self.resolver, result, external_nodes=graph_type == "all")
            if graph_type in {"calls", "all"}:
                calls(self.resolver, result)
            if graph_type in {"inheritance", "all"}:
                inheritance(self.resolver, result)
            if graph_type == "all":
                structure(self.resolver, result)
            self._graphs[graph_type] = result
        return self._graphs[graph_type]

    def select_module(self, selector: str) -> str:
        """Select a dependency node by relative path, ID or unique module name."""
        graph = self.relationships().graph
        canonical = PurePosixPath(selector.replace("\\", "/")).as_posix()
        for value in (selector, "module:" + canonical):
            if graph.has_node(value):
                return value
        paths = self.resolver.module_to_files.get(selector, [])
        if len(paths) == 1:
            return "module:" + paths[0]
        if paths:
            raise ValueError(f"Ambiguous module {selector!r}. Use one of: {', '.join(sorted(paths))}.")
        raise ValueError(f"Unknown module {selector!r}. Use an included repository-relative Python path.")

    def direct_dependencies(self, selector: str, *, reverse: bool = False) -> tuple[str, ...]:
        return self.relationships().graph.neighbors(self.select_module(selector), reverse=reverse)

    def transitive_dependencies(self, selector: str, *, reverse: bool = False) -> list[str]:
        graph = self.relationships().graph
        return bfs(graph, self.select_module(selector), reverse=reverse).order[1:]

    def class_lineage(self, identifier: str) -> ClassLineage:
        """Find local parents, children, ancestors and descendants for one class."""
        graph = self.relationships("inheritance").graph
        ancestors = bfs(graph, identifier).order[1:]
        descendants = bfs(graph, identifier, reverse=True).order[1:]
        return ClassLineage(
            list(graph.outgoing(identifier)), list(graph.incoming(identifier)),
            ancestors, descendants,
        )

    def report(self, graph_type: str = "dependencies", *, topological: bool = False) -> GraphResult:
        rel = self.relationships(graph_type)
        graph = rel.graph
        components = strongly_connected(graph)
        cyclic = cycles(graph, components)
        metrics = measure(graph, components)
        nodes, edges = list(graph.nodes()), list(graph.edges())
        external_ids = {node.id for node in nodes if node.kind == "external_module"}
        internal_count = linked = 0
        calls_graph = graph_type == "calls"
        references: Counter[str] = Counter()
        import_sites: Counter[str] = Counter()
        direct_recursion = []
        for edge in edges:
            if edge.target in external_ids:
                continue
            internal_count += 1
            if edge.relationship in {"IMPORTS", "CALLS", "INHERITS_FROM"}:
                linked += len(edge.evidence)
            if edge.relationship == "CALLS":
                references[edge.target] += len(edge.evidence)
                if edge.source == edge.target:
                    direct_recursion.append(edge.source)
            elif edge.relationship == "IMPORTS":
                import_sites[edge.target] += len(edge.evidence)
        callable_nodes = [node.id for node in nodes if node.kind in {"function", "method"}]
        ranked_in = references if calls_graph else metrics.indegrees
        observations = linked + len(rel.external) + len(rel.external_bases) + len(rel.unresolved)
        summary = GraphSummary(
            internal_edges=internal_count, external_imports=len(rel.external),
            external_bases=len(rel.external_bases), unresolved=len(rel.unresolved),
            resolution_coverage_percent=100 * linked / observations if observations else None,
            most_referenced=sorted((node for node, degree in ranked_in.items() if degree),
                                   key=lambda node: (-ranked_in[node], node)),
            most_outgoing=sorted((node for node, degree in metrics.outdegrees.items() if degree),
                                 key=lambda node: (-metrics.outdegrees[node], node)),
            most_imported=sorted(import_sites, key=lambda node: (-import_sites[node], node)),
            import_sites=dict(sorted(import_sites.items())),
            static_references=dict(sorted(references.items())),
            unreferenced=[node for node in callable_nodes if node not in references] if calls_graph else [],
            direct_recursion=sorted(direct_recursion),
            mutual_recursion=[component.members for component in cyclic
                              if calls_graph and len(component.members) > 1],
            maximum_inheritance_depth=maximum_inheritance_depth(graph)
            if graph_type == "inheritance" else None,
        )
        if graph_type != "dependencies":
            for component in cyclic:
                component.suggestion = "Review the reported relationship sites and their assumptions."
        return GraphResult(
            self.analysis.repository_name, graph_type, nodes, edges, summary, metrics,
            cyclic, rel.unresolved, rel.external, rel.external_bases, self.warnings,
            dependency_order(graph) if topological else None,
        )
