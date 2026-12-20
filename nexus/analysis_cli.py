"""Phase 2 argument registration and output dispatch."""
import argparse
import logging
import sys
from collections.abc import Callable
from pathlib import Path

from .analysis.config import AnalysisConfig
from .models.code_analysis import SYMBOL_KINDS, SearchResult
from .reports.analysis_report import analysis_dashboard, symbol_rows, warning_rows, write_analysis_json
from .reports.report_generator import save_report


SECTIONS = {
    "summary": "overview and documentation coverage",
    "functions": "list functions and methods",
    "classes": "list classes",
    "imports": "show imports and module frequencies",
    "complexity": "rank named callables by complexity",
    "quality": "show maintainability findings",
    "calls": "show syntactic call sites",
}


def _bands(value: str) -> tuple[int, int, int]:
    try:
        low, moderate, high = (int(part) for part in value.split(","))
        if 1 <= low < moderate < high:
            return low, moderate, high
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected three increasing positive limits, e.g. 5,10,20")


def register_analysis_commands(subparsers, number: Callable[[str], int]) -> None:
    """Add Phase 2 subcommands without importing the analysis engine."""
    defaults = AnalysisConfig()
    for name, description in (
        ("analyze", "analyze Python source without executing it"),
        ("search", "find symbols in Python source"),
    ):
        command = subparsers.add_parser(name, help=description, description=description)
        command.add_argument("directory", type=Path)
        command.add_argument("--file", help="only analyze this repository-relative Python file")
        command.add_argument("--top", type=number, default=10, help="maximum rows per terminal section")
        command.add_argument("--exclude", action="append", default=[], metavar="NAME",
                             help="exclude a directory basename (repeatable)")
        command.add_argument("--json", action="store_true", help="write JSON to stdout")
        command.add_argument("--output", type=Path, help="also save a JSON report")
        command.add_argument("--overwrite", action="store_true", help="replace an existing report")
        command.add_argument("--verbose", action="store_true", help="show progress on stderr")
        command.add_argument("--max-source-bytes", type=number, default=defaults.max_source_bytes,
                             help="source bytes per file (default: 524288)")
        command.add_argument("--max-ast-nodes", type=number, default=defaults.max_ast_nodes,
                             help="AST nodes per file (default: 40000)")
        if name == "search":
            command.add_argument("--name", help="symbol name to find")
            command.add_argument("--type", choices=SYMBOL_KINDS, help="filter by symbol kind")
            command.add_argument("--qualified", action="store_true", help="match the qualified name")
            command.add_argument("--ignore-case", action="store_true", help="case-fold the name")
            command.add_argument("--partial", action="store_true", help="match a substring")
        else:
            for flag, help_text in SECTIONS.items():
                command.add_argument(f"--{flag}", action="store_true", help=help_text)
            command.add_argument("--function-lines", type=number, default=defaults.function_lines)
            command.add_argument("--parameters", type=number, default=defaults.parameters)
            command.add_argument("--nesting", type=number, default=defaults.nesting)
            command.add_argument("--quality-complexity", type=number, default=defaults.quality_complexity)
            command.add_argument("--file-lines", type=number, default=defaults.file_lines)
            command.add_argument("--complexity-bands", type=_bands, default=defaults.complexity_bands,
                                 metavar="LOW,MODERATE,HIGH")


def run_analysis(
    args: argparse.Namespace, logger: logging.Logger, print_line: Callable[[str, str], None],
) -> int:
    from .analysis.engine import AnalysisEngine
    from .analysis.symbol_index import SymbolIndex

    config = AnalysisConfig(
        max_source_bytes=args.max_source_bytes, max_ast_nodes=args.max_ast_nodes,
        **{setting: getattr(args, setting) for setting in (
            "function_lines", "parameters", "nesting", "quality_complexity",
            "file_lines", "complexity_bands",
        ) if hasattr(args, setting)},
    )
    logger.info("Analyzing %s", args.directory)
    analysis = AnalysisEngine(config, exclusions=args.exclude).analyze(
        args.directory, file=args.file, excluded_file=args.output,
    )
    logger.info("Analyzed %d/%d Python files", analysis.summary.analyzed, analysis.summary.discovered)
    result = analysis
    if args.command == "search":
        index = SymbolIndex(symbol for file in analysis.files for symbol in file.symbols)
        matches = index.search(args.name, kind=args.type, partial=args.partial,
                               ignore_case=args.ignore_case, qualified=args.qualified)
        result = SearchResult(analysis.repository_name, len(matches), matches, analysis.warnings)
    if args.output is not None:
        save_report(args.output, lambda stream: write_analysis_json(stream, result),
                    overwrite=args.overwrite)
        logger.info("Saved %s", args.output)
    if args.json:
        write_analysis_json(sys.stdout, result)
        return 0
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    if isinstance(result, SearchResult):
        print_line(f"SYMBOL SEARCH | {result.repository_name} | {result.matched} matches", encoding)
        for row in symbol_rows(result.symbols, args.top):
            print_line(row, encoding)
        for row in warning_rows(result.warnings, args.top):
            print_line(row, encoding)
    else:
        sections = {option for option in SECTIONS if getattr(args, option)}
        for row in analysis_dashboard(result, sections, args.top):
            print_line(row, encoding)
    return 0
