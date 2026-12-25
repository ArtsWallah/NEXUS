"""Discover Python files, analyze one tree at a time and aggregate results."""
import ast
import stat
from collections import Counter, defaultdict
from collections.abc import Iterable
from heapq import nsmallest
from os import stat_result
from pathlib import Path, PurePosixPath
from time import perf_counter

from ..core.discovery import InventoryBudget, RepositoryLimitError, resolve_repository, walk_repository
from ..models.code_analysis import (
    METHOD_KINDS, AnalysisResult, AnalysisSummary, AnalysisWarning, BindingFacts, FileAnalysis,
)
from ..models.repository import ScanWarning
from ..utils.constants import DEFAULT_EXCLUSIONS
from .ast_parser import PythonASTParser
from .bindings import record_bindings
from .call_extractor import CallExtractor
from .complexity_analyzer import BANDS, ComplexityAnalyzer
from .config import AnalysisConfig
from .import_analyzer import CLASSIFICATIONS, ImportAnalyzer
from .quality_analyzer import QualityAnalyzer
from .symbol_extractor import FUNCTIONS, Scope, SymbolExtractor, assignment_symbols


def _summarize(files: list[FileAnalysis]) -> AnalysisSummary:
    statuses = Counter(file.status for file in files)
    classes = functions = methods = asynchronous = nested = imports = calls = 0
    public_functions = documented_functions = public_classes = documented_classes = 0
    measured = complexity_sum = maximum = nesting = 0
    review_count = 0
    distribution = dict.fromkeys(BANDS, 0)
    classifications = dict.fromkeys(CLASSIFICATIONS, 0)
    severities = dict.fromkeys(("INFO", "LOW", "MEDIUM", "HIGH"), 0)
    modules: Counter[str] = Counter()
    rules: Counter[str] = Counter()

    for file in files:
        review = {finding.symbol_id for finding in file.findings}
        calls += len(file.calls)
        imports += len(file.imports)
        for imported in file.imports:
            classifications[imported.classification] += 1
            key = imported.absolute_module or "." * imported.level + (imported.module or "")
            if key:
                modules[key] += 1
        for symbol in file.symbols:
            if symbol.kind == "class":
                classes += 1
                if symbol.public:
                    public_classes += 1
                    documented_classes += bool(symbol.documented)
            elif symbol.kind == "function" or symbol.kind in METHOD_KINDS:
                functions += symbol.kind == "function"
                methods += symbol.kind in METHOD_KINDS
                asynchronous += symbol.is_async
                nested += symbol.nested and symbol.kind == "function"
                review_count += symbol.id in review
                if symbol.public:
                    public_functions += 1
                    documented_functions += bool(symbol.documented)
            if symbol.complexity is not None:
                metric = symbol.complexity
                measured += 1
                complexity_sum += metric.score
                maximum = max(maximum, metric.score)
                nesting = max(nesting, metric.nesting)
                distribution[metric.band] += 1
        for finding in file.findings:
            rules[finding.rule] += 1
            severities[finding.severity] += 1

    def ordered(counter: Counter[str]) -> dict[str, int]:
        return dict(sorted(counter.items(), key=lambda pair: (-pair[1], pair[0])))

    ranked = nsmallest(
        10,
        ((-item.complexity.score, item.path, item.line, item.column, item.id)
         for file in files for item in file.symbols if item.complexity is not None),
    )
    return AnalysisSummary(
        discovered=len(files), analyzed=statuses["analyzed"], failed=statuses["failed"],
        skipped=statuses["skipped"],
        coverage_percent=100 * statuses["analyzed"] / len(files) if files else None,
        classes=classes, functions=functions, methods=methods, async_functions=asynchronous,
        nested_functions=nested, imports=imports, unique_modules=len(modules),
        modules_by_frequency=ordered(modules), imports_by_classification=classifications, calls=calls,
        average_complexity=complexity_sum / measured if measured else None,
        max_complexity=maximum if measured else None, complexity_distribution=distribution,
        most_complex_symbol_ids=[key[-1] for key in ranked],
        max_nesting=nesting if measured else None, findings=sum(severities.values()),
        findings_by_severity=severities, findings_by_rule=ordered(rules),
        functions_requiring_review=review_count,
        public_functions=public_functions, documented_functions=documented_functions,
        public_classes=public_classes, documented_classes=documented_classes,
    )


class AnalysisEngine:
    """Coordinate static analyzers without passing source or ASTs into reports."""

    def __init__(
        self, config: AnalysisConfig | None = None, exclusions: Iterable[str] = (),
    ) -> None:
        self.config = config if config is not None else AnalysisConfig()
        self.exclusions = DEFAULT_EXCLUSIONS.union(name.casefold() for name in exclusions)
        self.parser = PythonASTParser(self.config)

    def analyze(
        self, directory: str | Path, *, file: str | None = None,
        excluded_file: str | Path | None = None, collect_bindings: bool = False,
        budget: InventoryBudget | None = None, max_records: int | None = None,
        expected_root: Path | None = None,
    ) -> AnalysisResult:
        started = perf_counter()
        root, omitted = resolve_repository(directory, excluded_file, expected_root=expected_root)
        if file is not None:
            target = PurePosixPath(file.replace("\\", "/"))
            if target.is_absolute() or not target.parts or ".." in target.parts or ":" in target.parts[0]:
                raise ValueError("--file must be a Python path relative to the repository.")
            file = target.as_posix()
        discovery: list[ScanWarning] = []
        candidates = [
            (relative, path, info)
            for path, relative, info in walk_repository(
                root, omitted, self.exclusions, discovery, budget=budget,
            )
            if stat.S_ISREG(info.st_mode) and self.parser.eligible(relative)
        ]
        candidates.sort(key=lambda candidate: candidate[0])
        classifier = ImportAnalyzer([relative for relative, _, _ in candidates], root.name)
        warnings = [AnalysisWarning(item.path, item.code, item.message) for item in discovery]
        files: list[FileAnalysis] = []
        record_count = 0
        for relative, path, info in candidates:
            if file is not None and file != relative:
                continue
            result, warning = self._analyze_file(path, relative, info, classifier, collect_bindings)
            if max_records is not None:
                record_count += (len(result.symbols) + len(result.imports)
                                 + len(result.calls) + len(result.findings))
                if result.bindings is not None:
                    record_count += (len(result.bindings.parents) + len(result.bindings.mutations)
                                     + sum(map(len, result.bindings.blockers.values())))
                if record_count > max_records:
                    raise RepositoryLimitError("Analysis record limit exceeded.")
            files.append(result)
            if warning is not None:
                warnings.append(warning)
        if file is not None and not files:
            raise ValueError(f"No included Python source file matches {file!r}.")
        summary = _summarize(files)
        warnings.sort(key=lambda item: (item.path, item.line or 0, item.code))
        return AnalysisResult(
            root.name or "<root>", perf_counter() - started, summary, files, warnings,
        )

    def _analyze_file(
        self, path: Path, relative: str, info: stat_result, classifier: ImportAnalyzer,
        collect_bindings: bool,
    ) -> tuple[FileAnalysis, AnalysisWarning | None]:
        parsed = self.parser.parse(path, relative, info)
        result = FileAnalysis(relative, parsed.status, parsed.physical_lines)
        if parsed.tree is None or parsed.physical_lines is None:
            return result, parsed.warning
        facts = BindingFacts()
        if collect_bindings:
            result.bindings = facts

        quality = QualityAnalyzer(self.config, relative)
        complexity = ComplexityAnalyzer()
        calls = CallExtractor()
        scopes: dict[str, Scope] = {}
        imports_by_scope: dict[str | None, set[str]] = defaultdict(set)
        from_imports: dict[str | None, set[str]] = defaultdict(set)
        result.findings.extend(quality.file(parsed.physical_lines))
        for node, scope, definition in SymbolExtractor().walk(parsed.tree, relative):
            record_bindings(facts, node, scope)
            if scope.id is not None:
                scopes[scope.id] = scope
            if definition is not None and isinstance(node, (*FUNCTIONS, ast.ClassDef)):
                if self.config.measure_complexity and isinstance(node, FUNCTIONS):
                    definition.complexity = complexity.measure(node, self.config.complexity_bands)
                result.symbols.append(definition)
                result.findings.extend(quality.definition(node, definition))
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                result.symbols.extend(assignment_symbols(node, relative, scope))
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                result.imports.extend(classifier.extract(node, relative, scope))
                if isinstance(node, ast.Import):
                    imports_by_scope[scope.id].update(
                        name.asname or name.name.partition(".")[0] for name in node.names
                    )
                else:
                    from_imports[scope.id].update(name.asname or name.name for name in node.names)
            if isinstance(node, ast.Call):
                result.calls.append(calls.extract(node, relative, scope))
            if isinstance(node, (ast.ExceptHandler, ast.Import, ast.ImportFrom)):
                result.findings.extend(quality.statement(node, scope))

        blocked = {scope: names.copy() for scope, names in facts.blockers.items()}
        for scope, names in from_imports.items():
            blocked.setdefault(scope, set()).update(names)
        for symbol in result.symbols:
            if symbol.parameters:
                blocked.setdefault(symbol.id, set()).update(item.name for item in symbol.parameters)
        calls.classify_module_calls(result.calls, imports_by_scope, scopes, blocked)
        result.symbols.sort(key=lambda item: (item.line, item.column, item.kind))
        result.imports.sort(key=lambda item: item.line)
        result.calls.sort(key=lambda item: item.line)
        result.findings.sort(key=lambda item: (item.line, item.rule, item.symbol))
        return result, None
