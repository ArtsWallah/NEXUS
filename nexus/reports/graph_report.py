"""Plain-text dashboards and versioned Phase 3 report serialization."""
from collections.abc import Iterator
from itertools import islice
from typing import TextIO

from ..graph.directed_graph import DirectedGraph
from ..graph.exporter import GraphExport
from ..models.graph import GraphResult, ImpactReport, PathReport
from .report_generator import write_json_document

GRAPH_SCHEMA_VERSION = 1


def write_graph_json(
    stream: TextIO, result: GraphResult | ImpactReport | PathReport | GraphExport,
) -> None:
    kinds = {GraphResult: "knowledge_graph", ImpactReport: "change_impact",
             PathReport: "dependency_path", GraphExport: "graph_export"}
    write_json_document(stream, result, GRAPH_SCHEMA_VERSION, report_kind=kinds[type(result)])


def _label(graph: DirectedGraph, identifier: str) -> str:
    node = graph.node(identifier)
    if node.kind == "module":
        return node.path or node.label
    return f"{node.label} ({node.path}:{node.line})" if node.path and node.line else node.label


def graph_dashboard(
    report: GraphResult, graph: DirectedGraph, *, top: int, show_cycles: bool,
    show_metrics: bool, summary_only: bool,
) -> Iterator[str]:
    summary, metrics = report.summary, report.metrics
    yield f"KNOWLEDGE GRAPH | {report.repository_name} | {report.graph_type}"
    yield (f"Nodes {metrics.nodes} | edges {metrics.edges} | isolated {len(metrics.isolated)} "
           f"| cyclic components {len(report.cycles)}")
    coverage = summary.resolution_coverage_percent
    yield (f"External import observations {summary.external_imports} | "
           f"unresolved relationships {summary.unresolved} | "
           f"local resolution coverage {f'{coverage:.1f}%' if coverage is not None else 'unavailable'}")
    if report.graph_type == "calls":
        yield (f"Direct recursion {len(summary.direct_recursion)} | "
               f"mutual recursion {len(summary.mutual_recursion)} | "
               f"no observed incoming calls {len(summary.unreferenced)}")
    if report.graph_type == "inheritance":
        depth = summary.maximum_inheritance_depth
        yield f"Maximum observed local inheritance depth {depth if depth is not None else 'unavailable'}"
    if summary.external_bases:
        yield f"External base observations {summary.external_bases}"
    if show_metrics:
        yield (f"Density {metrics.density:.4f} | average degree {metrics.average_degree:.2f} | "
               f"maximum degree {metrics.maximum_degree}")
        yield f"Weak components {metrics.weak_components} | strong components {metrics.strong_components}"
    if not summary_only:
        if report.graph_type != "calls":
            yield "\nMOST INCOMING NEIGHBORS"
            for node in islice(summary.most_referenced, top):
                yield f"  {_label(graph, node)}  {metrics.indegrees[node]}"
        else:
            yield "\nMOST OBSERVED INCOMING STATIC CALL SITES"
            for node in islice(summary.most_referenced, top):
                yield f"  {_label(graph, node)}  {summary.static_references[node]}"
        yield "\nMOST OUTGOING NEIGHBORS"
        for node in islice(summary.most_outgoing, top):
            yield f"  {_label(graph, node)}  {metrics.outdegrees[node]}"
        if summary.most_imported:
            yield "\nMOST LOCAL IMPORT SITES"
            for node in islice(summary.most_imported, top):
                yield f"  {_label(graph, node)}  {summary.import_sites[node]}"
        if report.unresolved:
            yield "\nUNRESOLVED OR AMBIGUOUS"
            for item in islice(report.unresolved, top):
                evidence = item.evidence
                yield f"  {evidence.path}:{evidence.line} [{evidence.status}] {item.expression}"
                yield f"    {evidence.explanation}"
    if show_cycles:
        yield f"\nCYCLIC COMPONENTS | {len(report.cycles)}"
        for component in islice(report.cycles, top):
            yield "  Members: " + ", ".join(_label(graph, item) for item in islice(component.members, top))
            yield "  Loop: " + " -> ".join(_label(graph, item) for item in islice(component.path, top))
            if len(component.path) > top:
                yield f"    ({len(component.path) - top} path entries omitted)"
            for edge in islice(component.evidence, top):
                for evidence in islice(edge.evidence, top):
                    yield f"    {evidence.path}:{evidence.line}  {evidence.expression}"
            yield f"    {component.suggestion}"
    if report.topological is not None:
        order = report.topological
        status = "complete" if order.complete else f"partial, {len(order.blocked)} nodes blocked"
        yield f"\nDEPENDENCY-FIRST ORDER | {status}"
        for node in islice(order.order, top):
            yield f"  {_label(graph, node)}"
        if not order.complete and not show_cycles:
            yield f"  {len(report.cycles)} cyclic components. Use --cycles for paths and evidence."
    if report.warnings:
        yield f"\nSOURCE WARNINGS | {len(report.warnings)}"
        for warning in islice(report.warnings, top):
            yield f"  {warning.path} [{warning.code}] {warning.message}"


def impact_dashboard(report: ImpactReport, graph: DirectedGraph, top: int) -> Iterator[str]:
    impact = report.impact
    yield f"POTENTIAL CHANGE IMPACT | {_label(graph, impact.changed)}"
    yield (f"Direct {len(impact.direct)} | indirect {len(impact.indirect)} | "
           f"total {impact.total}/{impact.eligible_modules} ({impact.percent_affected:.1f}%)")
    if impact.depth_limit is not None:
        yield f"Maximum depth {impact.depth_limit}"
    for node, distance in islice(impact.distances.items(), top):
        path = impact.path_to(node) or []
        yield f"  distance {distance}  " + " -> ".join(_label(graph, item) for item in path)
    yield f"Unresolved or ambiguous imports {impact.unresolved_imports} | source warnings {len(report.warnings)}"


def path_dashboard(report: PathReport, graph: DirectedGraph) -> Iterator[str]:
    path = report.shortest_path
    yield "SHORTEST DEPENDENCY PATH" + (" | reverse" if path.reverse else "")
    if path.path is None:
        yield f"No observed path from {_label(graph, path.source)} to {_label(graph, path.target)}."
    else:
        yield f"Distance {path.distance} | " + " -> ".join(_label(graph, item) for item in path.path)
        for edge in path.evidence:
            for item in edge.evidence:
                yield f"  {item.path}:{item.line} [{item.status}] {item.expression}"
