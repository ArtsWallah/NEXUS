"""Python analysis, complexity, quality and symbol search endpoints."""
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import StringConstraints

from ...models.code_analysis import METHOD_KINDS, QualityFinding, SymbolInfo, SymbolKind
from ..dependencies import Page, Registry, collection, paginate
from ..exceptions import ApiFailure
from ..registry import Snapshot
from ..schemas import (
    AnalysisOptions, AnalysisOverview, Collection, ComplexityItem, ComplexityOverview, ImportView,
    RelativeFile, Severity, SnapshotView,
)
from ..services import AnalysisCache, analyze_project

router = APIRouter(prefix="/projects/{project_id}", tags=["Code intelligence"])
SearchName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


def _snapshot(project_id: UUID, registry: Registry) -> Snapshot[AnalysisCache]:
    return cast(Snapshot[AnalysisCache], registry.read(project_id, "analysis"))


def _overview(snapshot: Snapshot[AnalysisCache]) -> SnapshotView[AnalysisOverview]:
    result = snapshot.value.result
    summary = result.summary
    data = AnalysisOverview(
        discovered=summary.discovered, analyzed=summary.analyzed,
        failed=summary.failed, skipped=summary.skipped, coverage_percent=summary.coverage_percent,
        classes=summary.classes, functions=summary.functions, methods=summary.methods,
        imports=summary.imports, calls=summary.calls, findings=summary.findings,
        warnings=len(result.warnings), duration_seconds=result.duration_seconds,
    )
    return SnapshotView(snapshot=snapshot.info, data=data)


@router.post("/analyze", response_model=SnapshotView[AnalysisOverview])
def refresh_analysis(project_id: UUID, registry: Registry, payload: AnalysisOptions | None = None):
    """Analyze Python files and invalidate graphs derived from the previous analysis."""
    return _overview(analyze_project(registry, project_id, payload or AnalysisOptions()))


@router.get("/analysis/summary", response_model=SnapshotView[AnalysisOverview])
def analysis_summary(project_id: UUID, registry: Registry):
    """Read counts from the last completed analysis."""
    return _overview(_snapshot(project_id, registry))


@router.get("/functions", response_model=SnapshotView[Collection[SymbolInfo]])
def functions(project_id: UUID, registry: Registry, page: Page, file: RelativeFile | None = None):
    """List functions and methods, optionally in one repository-relative file."""
    result = _snapshot(project_id, registry)
    values = (item for item in result.value.symbols.symbols
              if (item.kind == "function" or item.kind in METHOD_KINDS)
              and (file is None or file == item.path))
    return SnapshotView(snapshot=result.info, data=paginate(values, page.bounds(registry)))


@router.get("/classes", response_model=SnapshotView[Collection[SymbolInfo]])
def classes(project_id: UUID, registry: Registry, page: Page, file: RelativeFile | None = None):
    """List classes, optionally in one repository-relative file."""
    result = _snapshot(project_id, registry)
    values = result.value.symbols.search(kind="class", file=file)
    return SnapshotView(snapshot=result.info, data=paginate(values, page.bounds(registry)))


@router.get("/imports", response_model=SnapshotView[Collection[ImportView]])
def imports(project_id: UUID, registry: Registry, page: Page, file: RelativeFile | None = None):
    """List import observations, including aliases and resolution classifications."""
    result = _snapshot(project_id, registry)
    observations = (item for record in result.value.result.files
                    if file is None or file == record.path for item in record.imports)
    selected = paginate(observations, page.bounds(registry))
    items = [ImportView.model_validate(item, from_attributes=True) for item in selected.items]
    return SnapshotView(snapshot=result.info, data=collection(
        items, selected.total, selected.offset, selected.limit,
    ))


@router.get("/complexity", response_model=SnapshotView[ComplexityOverview])
def complexity(project_id: UUID, registry: Registry, page: Page, file: RelativeFile | None = None):
    """Read project-wide metrics and a descending complexity ranking."""
    result = _snapshot(project_id, registry)
    summary = result.value.result.summary
    values = (item for item in result.value.complexity if file is None or file == item.path)
    selected = paginate(values, page.bounds(registry))
    items = [ComplexityItem(symbol_id=item.id, qualified_name=item.qualified_name, path=item.path,
                            line=item.line, complexity=item.complexity) for item in selected.items
             if item.complexity is not None]
    data = ComplexityOverview(
        average=summary.average_complexity, maximum=summary.max_complexity,
        max_nesting=summary.max_nesting, distribution=summary.complexity_distribution,
        results=collection(items, selected.total, selected.offset, selected.limit),
    )
    return SnapshotView(snapshot=result.info, data=data)


@router.get("/quality", response_model=SnapshotView[Collection[QualityFinding]])
def quality(
    project_id: UUID, registry: Registry, page: Page, file: RelativeFile | None = None,
    severity: Severity | None = None,
):
    """List maintainability findings by optional path or severity."""
    result = _snapshot(project_id, registry)
    values = (item for record in result.value.result.files
              if file is None or record.path == file for item in record.findings
              if severity is None or severity == item.severity)
    return SnapshotView(snapshot=result.info, data=paginate(values, page.bounds(registry)))


@router.get("/symbols/search", response_model=SnapshotView[Collection[SymbolInfo]])
def search(
    project_id: UUID, registry: Registry, page: Page, name: SearchName | None = None,
    file: RelativeFile | None = None, kind: Annotated[SymbolKind | None, Query(alias="type")] = None,
    ignore_case: bool = False, partial: bool = False, qualified: bool = False,
):
    """Search the cached symbol index by name, file or kind."""
    if name is None and (ignore_case or partial or qualified or (file is None and kind is None)):
        raise ApiFailure(400, "invalid_search",
                         "Provide a name, file or symbol type. Search mode flags require a name.")
    result = _snapshot(project_id, registry)
    values = result.value.symbols.search(name, file=file, kind=kind, partial=partial,
                                         ignore_case=ignore_case, qualified=qualified)
    return SnapshotView(snapshot=result.info, data=paginate(values, page.bounds(registry)))
