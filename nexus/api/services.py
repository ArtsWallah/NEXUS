"""Run existing engines under API budgets and publish reusable snapshots."""
from dataclasses import dataclass
from typing import cast
from uuid import UUID

from ..analysis.config import AnalysisConfig
from ..analysis.engine import AnalysisEngine
from ..analysis.symbol_index import SymbolIndex
from ..core.discovery import RepositoryPathError
from ..core.scanner import RepositoryScanner
from ..graph.directed_graph import DirectedGraph
from ..graph.engine import GraphEngine
from ..models.code_analysis import AnalysisResult, SymbolInfo
from ..models.graph import GraphResult
from ..models.repository import ScanResult
from .exceptions import ApiFailure, rejected_path
from .registry import ProjectRegistry, Snapshot
from .schemas import AnalysisOptions, GraphOptions, ScanOptions


def budgeted(value: int | None, ceiling: int) -> int:
    if value is not None and value > ceiling:
        raise ApiFailure(413, "option_limit", "The requested option exceeds the configured limit.")
    return ceiling if value is None else value


@dataclass(slots=True)
class AnalysisCache:
    result: AnalysisResult
    symbols: SymbolIndex
    complexity: list[SymbolInfo]
    engine: GraphEngine


@dataclass(slots=True)
class GraphCache:
    engine: GraphEngine
    graph: DirectedGraph
    report: GraphResult


def scan_project(registry: ProjectRegistry, project_id: UUID, options: ScanOptions) -> Snapshot[ScanResult]:
    settings = registry.settings
    text_bytes = budgeted(options.max_text_bytes, settings.max_text_bytes)
    with registry.operation(project_id) as project:
        registry.clear(project, scan=True)
        try:
            result = RepositoryScanner(options.exclusions, text_bytes).scan(
                project.root, duplicates=options.duplicates, budget=settings.inventory,
                expected_root=project.root,
            )
        except (OSError, RepositoryPathError):
            raise rejected_path() from None
        return registry.publish(project, "scan", result)


def analyze_project(
    registry: ProjectRegistry, project_id: UUID, options: AnalysisOptions,
) -> Snapshot[AnalysisCache]:
    settings = registry.settings
    config = AnalysisConfig(
        max_source_bytes=budgeted(options.max_source_bytes, settings.max_source_bytes),
        max_ast_nodes=budgeted(options.max_ast_nodes, settings.max_ast_nodes),
    )
    with registry.operation(project_id) as project:
        registry.clear(project)
        try:
            result = AnalysisEngine(config, exclusions=options.exclusions).analyze(
                project.root, collect_bindings=True, budget=settings.inventory,
                max_records=settings.max_analysis_records, expected_root=project.root,
            )
        except (OSError, RepositoryPathError):
            raise rejected_path() from None
        symbols = SymbolIndex(item for file in result.files for item in file.symbols)
        scores = sorted(
            (item for item in symbols.symbols if item.complexity is not None),
            key=lambda item: (-item.complexity.score, item.path, item.line, item.column),
        )
        return registry.publish(project, "analysis", AnalysisCache(
            result, symbols, scores, GraphEngine(
                result, max_nodes=settings.max_graph_nodes, max_edges=settings.max_graph_edges,
            ),
        ))


def graph_project(
    registry: ProjectRegistry, project_id: UUID, options: GraphOptions,
) -> Snapshot[GraphCache]:
    with registry.operation(project_id) as project:
        key = f"graph:{options.type}"
        cached = registry.current(project, key)
        if cached is not None:
            return cast(Snapshot[GraphCache], cached)
        analysis = cast(Snapshot[AnalysisCache], registry.read(project_id, "analysis"))
        engine = analysis.value.engine
        graph = engine.relationships(options.type).graph
        report = engine.report(options.type)
        return registry.publish(project, key, GraphCache(engine, graph, report), analysis=analysis.info)
