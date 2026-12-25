"""Pydantic contracts for the versioned local API."""
import re
from datetime import datetime
from typing import Annotated, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from ..models.code_analysis import ComplexityMetrics
from ..models.graph import EdgeEvidence, Relationship


def relative_path(value: str) -> str:
    """Accept portable relative paths without traversal, devices or Windows streams."""
    if value == ".":
        return value
    value = value.replace("\\", "/")
    parts = value.split("/")
    for part in parts:
        stem = part.split(".", 1)[0].rstrip().upper()
        if (not part or part in {".", ".."} or part.endswith((".", " "))
                or any(char in '<>:"|?*' or ord(char) < 32 for char in part)
                or re.fullmatch(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³]", stem)):
            raise ValueError("Use a portable path relative to the selected workspace.")
    return value


def relative_file(value: str) -> str:
    value = relative_path(value)
    if value == ".":
        raise ValueError("A repository-relative file path is required.")
    return value


def basename(value: str) -> str:
    value = relative_file(value)
    if "/" in value:
        raise ValueError("Use a directory basename.")
    return value


RelativeDirectory = Annotated[str, StringConstraints(min_length=1, max_length=500),
                              AfterValidator(relative_path)]
RelativeFile = Annotated[str, StringConstraints(min_length=1, max_length=500),
                         AfterValidator(relative_file)]
DirectoryName = Annotated[str, StringConstraints(min_length=1, max_length=120),
                          AfterValidator(basename)]
GraphType = Literal["dependencies", "calls", "inheritance"]
Severity = Literal["INFO", "LOW", "MEDIUM", "HIGH"]
T = TypeVar("T")


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectCreate(RequestModel):
    model_config = ConfigDict(json_schema_extra={
        "examples": [{"name": "Shop graph sample", "path": "graph_sample", "workspace": 0}],
    })
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    path: RelativeDirectory
    workspace: int = Field(0, ge=0, description="Zero-based index of a configured workspace root.")


class ProjectView(BaseModel):
    id: UUID
    name: str
    path: str
    workspace: int
    registered_at: datetime
    last_analysis_at: datetime | None


class ScanOptions(RequestModel):
    exclusions: list[DirectoryName] = Field(default_factory=list, max_length=20)
    duplicates: bool = False
    max_text_bytes: int | None = Field(None, ge=0)


class AnalysisOptions(RequestModel):
    exclusions: list[DirectoryName] = Field(default_factory=list, max_length=20)
    max_source_bytes: int | None = Field(None, ge=0)
    max_ast_nodes: int | None = Field(None, ge=1)


class GraphOptions(RequestModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"type": "dependencies"}, {"type": "calls"}]})
    type: GraphType = "dependencies"


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    workspaces_configured: int


class Version(BaseModel):
    api_version: Literal["v1"] = "v1"
    nexus_version: str


class ErrorDetail(BaseModel):
    location: str
    reason: str


class ApiErrorView(BaseModel):
    code: str
    message: str
    request_id: str
    details: list[ErrorDetail] = Field(default_factory=list)


class SnapshotInfo(BaseModel):
    revision: int
    captured_at: datetime
    freshness: Literal["snapshot"] = "snapshot"
    analysis_revision: int | None = None
    analysis_captured_at: datetime | None = None


class SnapshotView(BaseModel, Generic[T]):
    snapshot: SnapshotInfo
    data: T


class Collection(BaseModel, Generic[T]):
    items: list[T]
    total: int
    offset: int
    limit: int
    next_offset: int | None


class ScanSummary(BaseModel):
    total_files: int
    total_subdirectories: int
    total_bytes: int
    analyzed_files: int
    physical_lines: int | None
    blank_lines: int | None
    nonblank_lines: int | None
    primary_language: str | None
    empty_files: int
    skipped_files: int
    redundant_copies: int | None
    warnings: int
    duration_seconds: float


class AnalysisOverview(BaseModel):
    discovered: int
    analyzed: int
    failed: int
    skipped: int
    coverage_percent: float | None
    classes: int
    functions: int
    methods: int
    imports: int
    calls: int
    findings: int
    warnings: int
    duration_seconds: float


class ImportView(BaseModel):
    module: str | None
    symbol: str | None
    alias: str | None
    level: int
    path: str
    line: int
    column: int
    parent_scope: str
    parent_id: str | None
    classification: str
    absolute_module: str | None
    shadows_stdlib: bool


class ComplexityItem(BaseModel):
    symbol_id: str
    qualified_name: str
    path: str
    line: int
    complexity: ComplexityMetrics


class ComplexityOverview(BaseModel):
    average: float | None
    maximum: int | None
    max_nesting: int | None
    distribution: dict[str, int]
    results: Collection[ComplexityItem]


class GraphOverview(BaseModel):
    type: GraphType
    nodes: int
    edges: int
    cyclic_components: int
    external_imports: int
    external_bases: int
    unresolved_relationships: int
    resolution_coverage_percent: float | None
    maximum_inheritance_depth: int | None


class GraphMetricsView(BaseModel):
    density: float
    average_degree: float
    maximum_degree: int
    weak_components: int
    strong_components: int
    isolated_nodes: int


class NodeView(BaseModel):
    id: str
    label: str
    kind: str
    path: str | None
    line: int | None
    in_degree: int
    out_degree: int


class EdgeView(BaseModel):
    source: str
    target: str
    relationship: Relationship
    evidence: tuple[EdgeEvidence, ...]
    evidence_total: int
    evidence_truncated: bool


class CycleView(BaseModel):
    members: list[str]
    members_total: int
    path: list[str]
    path_total: int
    edges: list[EdgeView]
    edges_total: int
    truncated: bool
    suggestion: str


class ImpactItem(BaseModel):
    node: str
    distance: int
    dependency_path: list[str]


class ImpactView(BaseModel):
    changed: str
    direct: int
    indirect: int
    eligible_modules: int
    percent_affected: float | None
    unresolved_imports: int
    max_depth: int
    dependents: Collection[ImpactItem]


class PathView(BaseModel):
    source: str
    target: str
    reverse: bool
    max_depth: int
    path: list[str] | None
    distance: int | None
    evidence: list[EdgeView]


class UnresolvedView(BaseModel):
    source: str
    relationship: Relationship
    expression: str
    evidence: EdgeEvidence
    candidates: tuple[str, ...]
    candidates_total: int
