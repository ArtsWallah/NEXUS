"""Render Phase 2 summaries and versioned structured output."""
from collections.abc import Iterable, Iterator
from heapq import nsmallest
from itertools import islice
from typing import TextIO

from ..models.code_analysis import (
    METHOD_KINDS, AnalysisResult, AnalysisWarning, SearchResult, SymbolInfo,
)
from .report_generator import write_json_document

ANALYSIS_SCHEMA_VERSION = 1
SEVERITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3}


def write_analysis_json(stream: TextIO, result: AnalysisResult | SearchResult) -> None:
    kind = "python_analysis" if isinstance(result, AnalysisResult) else "symbol_search"
    write_json_document(stream, result, ANALYSIS_SCHEMA_VERSION, report_kind=kind)


def _counts(values: dict[str, int]) -> str:
    return ", ".join(f"{name} {amount}" for name, amount in values.items()) or "none"


def _coverage(documented: int, total: int) -> str:
    return f"{documented}/{total} ({documented / total:.1%})" if total else "unavailable"


def symbol_rows(symbols: Iterable[SymbolInfo], top: int) -> Iterator[str]:
    for item in islice(symbols, top):
        yield f"  {item.path}:{item.line}  {item.kind:<13} {item.qualified_name}"


def analysis_dashboard(
    result: AnalysisResult, sections: set[str], top: int,
) -> Iterator[str]:
    stats = result.summary
    coverage = (f"{stats.coverage_percent:.1f}%"
                if stats.coverage_percent is not None else "unavailable")
    yield f"REPOSITORY ANALYSIS | {result.repository_name}"
    yield (f"Python files {stats.discovered} | analyzed {stats.analyzed} | "
           f"failed {stats.failed} | skipped {stats.skipped}")
    yield f"Coverage {coverage} | duration {result.duration_seconds:.3f} s"

    overview = not sections or "summary" in sections
    if overview:
        yield "\nCODE STRUCTURE"
        yield (f"Classes {stats.classes} | standalone functions {stats.functions} | "
               f"methods {stats.methods} | async {stats.async_functions} | "
               f"nested functions {stats.nested_functions}")
        yield f"Imports {stats.imports} | calls {stats.calls}"
        yield "\nDOCUMENTATION"
        yield f"Public callables {_coverage(stats.documented_functions, stats.public_functions)}"
        yield f"Public classes {_coverage(stats.documented_classes, stats.public_classes)}"

    if overview or "complexity" in sections:
        yield "\nCOMPLEXITY"
        average = (f"{stats.average_complexity:.2f}"
                   if stats.average_complexity is not None else "unavailable")
        maximum = stats.max_complexity if stats.max_complexity is not None else "unavailable"
        nesting = stats.max_nesting if stats.max_nesting is not None else "unavailable"
        yield f"Average {average} | maximum {maximum} | max nesting {nesting}"
        yield _counts(stats.complexity_distribution)
        candidates = (symbol for file in result.files for symbol in file.symbols
                      if symbol.complexity is not None)
        for item in nsmallest(
            top, candidates,
            key=lambda symbol: (-symbol.complexity.score, symbol.path, symbol.line, symbol.column),
        ):
            metric = item.complexity
            yield (f"  {item.path}:{item.line}  {item.qualified_name}  "
                   f"{metric.score} {metric.band}, depth {metric.nesting}")

    if overview or "quality" in sections:
        yield "\nCODE QUALITY"
        yield (f"Findings {stats.findings} | functions requiring review "
               f"{stats.functions_requiring_review}")
        yield _counts(stats.findings_by_severity)
        yield "Most frequent: " + _counts(dict(islice(stats.findings_by_rule.items(), top)))
        if "quality" in sections:
            findings = (finding for file in result.files for finding in file.findings)
            for finding in nsmallest(
                top, findings, key=lambda item: (
                    SEVERITY_ORDER[item.severity], item.path, item.line, item.rule,
                ),
            ):
                yield (f"  {finding.path}:{finding.line} [{finding.severity}] {finding.rule} "
                       f"({finding.symbol})")
                yield f"    {finding.explanation} {finding.suggestion}"

    if "functions" in sections:
        yield "\nFUNCTIONS AND METHODS"
        yield from symbol_rows(
            (item for file in result.files for item in file.symbols
             if item.kind == "function" or item.kind in METHOD_KINDS), top,
        )
    if "classes" in sections:
        yield "\nCLASSES"
        yield from symbol_rows(
            (item for file in result.files for item in file.symbols if item.kind == "class"), top,
        )
    if "imports" in sections:
        yield f"\nIMPORTS | {stats.imports} bindings, {stats.unique_modules} unique modules"
        yield _counts(stats.imports_by_classification)
        yield "Most frequent: " + _counts(dict(islice(stats.modules_by_frequency.items(), top)))
        for item in islice((entry for file in result.files for entry in file.imports), top):
            module = "." * item.level + (item.module or "")
            binding = f"from {module} import {item.symbol}" if item.symbol else f"import {module}"
            alias = f" as {item.alias}" if item.alias else ""
            yield f"  {item.path}:{item.line} [{item.classification}] {binding}{alias}"
    if "calls" in sections:
        yield f"\nCALLS | {stats.calls} sites"
        for call in islice((entry for file in result.files for entry in file.calls), top):
            callee = call.callee or "<dynamic>"
            yield (f"  {call.path}:{call.line}  {call.caller} -> {callee} "
                   f"[{call.call_type}, {call.resolution}]")
    yield from warning_rows(result.warnings, top)


def warning_rows(warnings: list[AnalysisWarning], top: int) -> Iterator[str]:
    if warnings:
        yield f"\nWARNINGS | {len(warnings)}"
        for warning in islice(warnings, top):
            location = f"{warning.path}:{warning.line}" if warning.line else warning.path
            yield f"  {location} [{warning.code}] {warning.message}"
