"""Structured analysis results containing names and metrics, without source text."""
from dataclasses import dataclass, field
from typing import Literal

SymbolKind = Literal["function", "class", "method", "static_method", "class_method",
                     "variable", "attribute"]
SYMBOL_KINDS = ("function", "class", "method", "static_method", "class_method",
                "variable", "attribute")
METHOD_KINDS = frozenset({"method", "static_method", "class_method"})


@dataclass(slots=True)
class ParameterInfo:
    name: str
    kind: str
    annotation: str | None


@dataclass(slots=True)
class ComplexityMetrics:
    score: int
    band: str
    nesting: int


@dataclass(slots=True)
class SymbolInfo:
    id: str
    name: str
    qualified_name: str
    kind: SymbolKind
    path: str
    parent_scope: str
    parent_id: str | None
    line: int
    end_line: int
    column: int
    physical_lines: int
    is_async: bool = False
    documented: bool | None = None
    public: bool = False
    nested: bool = False
    decorators: list[str] = field(default_factory=list)
    parameters: list[ParameterInfo] = field(default_factory=list)
    parameter_count: int | None = None
    returns: str | None = None
    bases: list[str] = field(default_factory=list)
    complexity: ComplexityMetrics | None = None


@dataclass(slots=True)
class ImportInfo:
    module: str | None
    symbol: str | None
    alias: str | None
    level: int
    path: str
    line: int
    parent_scope: str
    parent_id: str | None
    classification: str
    absolute_module: str | None
    shadows_stdlib: bool
    column: int = field(default=0, metadata={"report": False})


@dataclass(slots=True)
class CallInfo:
    caller: str
    caller_id: str | None
    callee: str | None
    path: str
    line: int
    call_type: str
    resolution: str
    column: int = field(default=0, metadata={"report": False})


@dataclass(slots=True)
class BindingFacts:
    """Structural scope evidence consumed by later static resolution."""

    parents: dict[str, tuple[str | None, str]] = field(default_factory=dict)
    blockers: dict[str | None, set[str]] = field(default_factory=dict)
    mutations: set[str] = field(default_factory=set)


@dataclass(slots=True)
class QualityFinding:
    rule: str
    category: str
    severity: str
    path: str
    line: int
    symbol: str
    symbol_id: str | None
    explanation: str
    suggestion: str


@dataclass(slots=True)
class AnalysisWarning:
    path: str
    code: str
    message: str
    line: int | None = None


@dataclass(slots=True)
class FileAnalysis:
    path: str
    status: str
    physical_lines: int | None = None
    symbols: list[SymbolInfo] = field(default_factory=list)
    imports: list[ImportInfo] = field(default_factory=list)
    calls: list[CallInfo] = field(default_factory=list)
    findings: list[QualityFinding] = field(default_factory=list)
    bindings: BindingFacts | None = field(default=None, metadata={"report": False})


@dataclass(slots=True)
class AnalysisSummary:
    discovered: int
    analyzed: int
    failed: int
    skipped: int
    coverage_percent: float | None
    classes: int
    functions: int
    methods: int
    async_functions: int
    nested_functions: int
    imports: int
    unique_modules: int
    modules_by_frequency: dict[str, int]
    imports_by_classification: dict[str, int]
    calls: int
    average_complexity: float | None
    max_complexity: int | None
    complexity_distribution: dict[str, int]
    most_complex_symbol_ids: list[str]
    max_nesting: int | None
    findings: int
    findings_by_severity: dict[str, int]
    findings_by_rule: dict[str, int]
    functions_requiring_review: int
    public_functions: int
    documented_functions: int
    public_classes: int
    documented_classes: int


@dataclass(slots=True)
class AnalysisResult:
    repository_name: str
    duration_seconds: float
    summary: AnalysisSummary
    files: list[FileAnalysis]
    warnings: list[AnalysisWarning]


@dataclass(slots=True)
class SearchResult:
    repository_name: str
    matched: int
    symbols: list[SymbolInfo]
    warnings: list[AnalysisWarning]
