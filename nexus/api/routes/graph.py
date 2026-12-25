"""Cached graph projections, evidence and bounded traversal endpoints."""
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Query

from ...graph.impact_analyzer import ImpactAnalyzer, shortest_path
from ...models.graph import GraphEdge
from ..dependencies import Page, Registry, collection, paginate
from ..exceptions import ApiFailure
from ..registry import Snapshot
from ..schemas import (
    Collection, CycleView, EdgeView, GraphMetricsView, GraphOptions, GraphOverview, GraphType,
    ImpactItem, ImpactView, NodeView, PathView, RelativeFile, SnapshotView, UnresolvedView,
)
from ..services import GraphCache, budgeted, graph_project

router = APIRouter(prefix="/projects/{project_id}/graph", tags=["Knowledge graph"])
Projection = Annotated[GraphType, Query(alias="type", description="Cached graph projection.")]
Depth = Annotated[int | None, Query(ge=0, description="Maximum dependency hops to visit.")]


def _snapshot(project_id: UUID, registry: Registry, projection: GraphType) -> Snapshot[GraphCache]:
    return cast(Snapshot[GraphCache], registry.read(project_id, f"graph:{projection}"))


def _summary(result: Snapshot[GraphCache]) -> SnapshotView[GraphOverview]:
    report = result.value.report
    data = GraphOverview(
        type=report.graph_type, nodes=report.metrics.nodes, edges=report.metrics.edges,
        cyclic_components=len(report.cycles), external_imports=report.summary.external_imports,
        external_bases=report.summary.external_bases,
        unresolved_relationships=report.summary.unresolved,
        resolution_coverage_percent=report.summary.resolution_coverage_percent,
        maximum_inheritance_depth=report.summary.maximum_inheritance_depth,
    )
    return SnapshotView(snapshot=result.info, data=data)


def _edge(edge: GraphEdge, evidence_limit: int) -> EdgeView:
    return EdgeView(
        source=edge.source, target=edge.target, relationship=edge.relationship,
        evidence=edge.evidence[:evidence_limit], evidence_total=len(edge.evidence),
        evidence_truncated=len(edge.evidence) > evidence_limit,
    )


def _module(result: Snapshot[GraphCache], file: str) -> str:
    try:
        return result.value.engine.select_module(file)
    except ValueError:
        raise ApiFailure(404, "module_not_found",
                         "No unique graph module matches that repository-relative path.") from None


@router.post("", response_model=SnapshotView[GraphOverview])
def build_graph(project_id: UUID, registry: Registry, payload: GraphOptions | None = None):
    """Build a projection from the latest analysis, or reuse its existing projection."""
    return _summary(graph_project(registry, project_id, payload or GraphOptions()))


@router.get("/summary", response_model=SnapshotView[GraphOverview])
def graph_summary(project_id: UUID, registry: Registry, graph_type: Projection = "dependencies"):
    """Read graph counts and relationship coverage."""
    return _summary(_snapshot(project_id, registry, graph_type))


@router.get("/nodes", response_model=SnapshotView[Collection[NodeView]])
def nodes(project_id: UUID, registry: Registry, page: Page, graph_type: Projection = "dependencies"):
    """List projection nodes and their distinct-neighbor degrees."""
    result = _snapshot(project_id, registry, graph_type)
    report = result.value.report
    selected = paginate(report.nodes, page.bounds(registry, graph=True))
    items = [NodeView(id=node.id, label=node.label, kind=node.kind, path=node.path, line=node.line,
                      in_degree=report.metrics.indegrees[node.id],
                      out_degree=report.metrics.outdegrees[node.id]) for node in selected.items]
    return SnapshotView(snapshot=result.info, data=collection(
        items, selected.total, selected.offset, selected.limit,
    ))


@router.get("/edges", response_model=SnapshotView[Collection[EdgeView]])
def edges(project_id: UUID, registry: Registry, page: Page, graph_type: Projection = "dependencies"):
    """List edges with evidence status, bounded locations and explicit truncation."""
    result = _snapshot(project_id, registry, graph_type)
    selected = paginate(result.value.report.edges, page.bounds(registry, graph=True))
    items = [_edge(item, registry.settings.max_evidence) for item in selected.items]
    return SnapshotView(snapshot=result.info, data=collection(
        items, selected.total, selected.offset, selected.limit,
    ))


@router.get("/unresolved", response_model=SnapshotView[Collection[UnresolvedView]])
def unresolved(
    project_id: UUID, registry: Registry, page: Page, graph_type: Projection = "dependencies",
):
    """Inspect ambiguous, dynamic and unresolved sites kept outside the edge list."""
    result = _snapshot(project_id, registry, graph_type)
    selected = paginate(result.value.report.unresolved, page.bounds(registry, graph=True))
    preview = registry.settings.max_cycle_preview
    items = [UnresolvedView(
        source=item.source, relationship=item.relationship, expression=item.expression,
        evidence=item.evidence, candidates=item.candidates[:preview],
        candidates_total=len(item.candidates),
    ) for item in selected.items]
    return SnapshotView(snapshot=result.info, data=collection(
        items, selected.total, selected.offset, selected.limit,
    ))


@router.get("/cycles", response_model=SnapshotView[Collection[CycleView]])
def graph_cycles(
    project_id: UUID, registry: Registry, page: Page, graph_type: Projection = "dependencies",
):
    """List cyclic components and bounded previews of a representative closed path."""
    result = _snapshot(project_id, registry, graph_type)
    selected = paginate(result.value.report.cycles, page.bounds(registry, graph=True))
    preview = registry.settings.max_cycle_preview
    items = [CycleView(
        members=item.members[:preview], members_total=len(item.members),
        path=item.path[:preview], path_total=len(item.path),
        edges=[_edge(edge, registry.settings.max_evidence) for edge in item.evidence[:preview]],
        edges_total=len(item.evidence),
        truncated=max(len(item.members), len(item.path), len(item.evidence)) > preview,
        suggestion=item.suggestion,
    ) for item in selected.items]
    return SnapshotView(snapshot=result.info, data=collection(
        items, selected.total, selected.offset, selected.limit,
    ))


@router.get("/metrics", response_model=SnapshotView[GraphMetricsView])
def graph_metrics(project_id: UUID, registry: Registry, graph_type: Projection = "dependencies"):
    """Read density, degree aggregates and connectivity measures."""
    result = _snapshot(project_id, registry, graph_type)
    metrics = result.value.report.metrics
    return SnapshotView(snapshot=result.info, data=GraphMetricsView(
        density=metrics.density, average_degree=metrics.average_degree,
        maximum_degree=metrics.maximum_degree, weak_components=metrics.weak_components,
        strong_components=metrics.strong_components, isolated_nodes=len(metrics.isolated),
    ))


@router.get("/impact", response_model=SnapshotView[ImpactView])
def graph_impact(
    project_id: UUID, registry: Registry, page: Page, file: RelativeFile, depth: Depth = None,
):
    """Trace potential dependents through the cached dependency graph."""
    bounds = page.bounds(registry, graph=True)
    maximum = budgeted(depth, registry.settings.max_depth)
    result = _snapshot(project_id, registry, "dependencies")
    changed = _module(result, file)
    with registry.capacity():
        impact = ImpactAnalyzer().analyze(
            result.value.graph, changed, max_depth=maximum,
            unresolved_imports=result.value.report.summary.unresolved,
        )
    selected = paginate(impact.distances.items(), bounds)
    items = [ImpactItem(node=node, distance=distance, dependency_path=impact.path_to(node) or [])
             for node, distance in selected.items]
    return SnapshotView(snapshot=result.info, data=ImpactView(
        changed=impact.changed, direct=len(impact.direct), indirect=len(impact.indirect),
        eligible_modules=impact.eligible_modules, percent_affected=impact.percent_affected or 0.0,
        unresolved_imports=impact.unresolved_imports, max_depth=maximum,
        dependents=collection(items, selected.total, selected.offset, selected.limit),
    ))


@router.get("/path", response_model=SnapshotView[PathView])
def graph_path(
    project_id: UUID, registry: Registry, source: RelativeFile, target: RelativeFile,
    reverse: bool = False, depth: Depth = None,
):
    """Return one shortest dependency path within the depth limit, if observed."""
    maximum = budgeted(depth, registry.settings.max_depth)
    result = _snapshot(project_id, registry, "dependencies")
    start, end = _module(result, source), _module(result, target)
    with registry.capacity():
        path = shortest_path(result.value.graph, start, end, reverse=reverse, max_depth=maximum)
    return SnapshotView(snapshot=result.info, data=PathView(
        source=start, target=end, reverse=reverse, max_depth=maximum, path=path.path,
        distance=path.distance,
        evidence=[_edge(item, registry.settings.max_evidence) for item in path.evidence],
    ))
