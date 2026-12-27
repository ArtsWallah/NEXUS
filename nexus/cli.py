"""Parse CLI arguments and choose the requested report formats."""
import argparse
import sys
from collections.abc import Iterator
from pathlib import Path

from . import __version__
from .analysis_cli import register_analysis_commands, run_analysis
from .core.scanner import RepositoryScanner
from .core.tree_builder import TreeBuilder
from .graph_cli import register_graph_commands, run_graph, validate_graph_options
from .reports.report_generator import dashboard, save_json, validate_output, write_json
from .utils.constants import TEXT_LIMIT
from .utils.helpers import expand_user_path
from .utils.logger import diagnostic_logger


def _nonnegative(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a nonnegative integer") from None
    if number < 0:
        raise argparse.ArgumentTypeError("expected a nonnegative integer")
    return number


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="NEXUS offline repository intelligence")
    parser.add_argument("--version", action="version", version=f"NEXUS {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)
    scan = subparsers.add_parser(
        "scan", help="analyze a local directory",
    )
    scan.add_argument("directory", type=Path)
    scan.add_argument("--tree", action="store_true", help="include the directory tree")
    scan.add_argument("--depth", type=_nonnegative, help="tree depth, with root at zero")
    scan.add_argument("--sizes", action="store_true", help="show file sizes in the tree")
    scan.add_argument("--ascii", action="store_true", help="use ASCII tree branches")
    scan.add_argument("--duplicates", action="store_true", help="hash equal-size candidates")
    scan.add_argument("--json", action="store_true", help="write JSON to stdout")
    scan.add_argument("--output", type=Path, help="also save a JSON report")
    scan.add_argument("--overwrite", action="store_true", help="replace an existing output report")
    scan.add_argument("--exclude", action="append", default=[], metavar="NAME",
                      help="exclude a directory basename (repeatable)")
    scan.add_argument("--max-text-bytes", type=_nonnegative, default=TEXT_LIMIT,
                      help="maximum file size for line analysis (default: 2097152)")
    scan.add_argument("--verbose", action="store_true", help="show progress on stderr")
    register_analysis_commands(subparsers, _nonnegative)
    register_graph_commands(subparsers, _nonnegative)
    return parser


def _print_line(line: str, encoding: str) -> None:
    """Backslash-escape characters unsupported by the terminal."""
    print(line.encode(encoding, "backslashreplace").decode(encoding))


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return a process exit status."""
    parser = _parser()
    args = parser.parse_args(argv)
    if (args.command == "scan" and (args.depth is not None or args.sizes or args.ascii)
            and not args.tree):
        parser.error("--depth, --sizes and --ascii require --tree")
    if args.overwrite and args.output is None:
        parser.error("--overwrite requires --output")
    validate_graph_options(args, parser)
    if args.command == "search":
        if args.name is None and args.file is None and args.type is None:
            parser.error("search requires --name, --file or --type")
        if args.name is None and (args.partial or args.ignore_case or args.qualified):
            parser.error("--partial, --ignore-case and --qualified require --name")
    logger = diagnostic_logger(args.verbose)
    try:
        if args.output is not None:
            args.output = expand_user_path(args.output)
            if args.command != "scan" and args.output.suffix.casefold() in {".py", ".pyw", ".pyi"}:
                raise ValueError("An analysis report cannot use a Python source destination.")
            validate_output(args.output, overwrite=args.overwrite)
        if args.command != "scan":
            if args.command in {"graph", "impact", "path"}:
                return run_graph(args, logger, _print_line)
            return run_analysis(args, logger, _print_line)
        logger.info("Scanning %s", args.directory)
        result = RepositoryScanner(args.exclude, args.max_text_bytes).scan(
            args.directory, duplicates=args.duplicates, excluded_file=args.output,
        )
        logger.info("Collected metadata for %d files", result.stats.total_files)
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"

        def tree(ascii_only: bool = False) -> Iterator[str] | None:
            if args.tree:
                return TreeBuilder().lines(
                    result, max_depth=args.depth, show_sizes=args.sizes,
                    ascii_only=args.ascii or ascii_only,
                )
            return None

        if args.output is not None:
            save_json(args.output, result, tree(), overwrite=args.overwrite)
            logger.info("Saved %s", args.output)
        if args.json:
            write_json(sys.stdout, result, tree())
        else:
            for line in dashboard(result):
                _print_line(line, encoding)
            if args.tree:
                ascii_only = "├└│─".encode(encoding, "replace").decode(encoding) != "├└│─"
                print("\nDirectory tree")
                for line in tree(ascii_only) or ():
                    _print_line(line, encoding)
        return 0
    except KeyboardInterrupt:
        logger.error("Scan cancelled.")
        return 130
    except (OSError, ValueError) as error:
        logger.error("NEXUS: %s", error)
        return 1
