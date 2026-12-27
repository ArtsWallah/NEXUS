"""Register and dispatch graph, change-impact and path commands."""
import argparse
import logging
import sys
from collections.abc import Callable
from pathlib import Path


def register_graph_commands(subparsers, number: Callable[[str], int]) -> None:
    for name, description in (
        ("graph", "build Python dependency, call and inheritance graphs"),
        ("impact", "trace potential impact through reverse module dependencies"),
        ("path", "find one shortest observed module dependency path"),
    ):
        parser = subparsers.add_parser(name, help=description, description=description)
        parser.add_argument("directory", type=Path)
        parser.add_argument("--exclude", action="append", default=[], metavar="NAME",
                            help="exclude a directory basename (repeatable)")
        parser.add_argument("--json", action="store_true", help="write versioned JSON to stdout")
        parser.add_argument("--output", type=Path, help="save JSON or the selected export format")
        parser.add_argument("--overwrite", action="store_true", help="replace an existing output file")
        parser.add_argument("--verbose", action="store_true", help="show progress on stderr")
        if name != "path":
            parser.add_argument("--top", type=number, default=10, help="terminal rows per section")
        if name == "graph":
            parser.add_argument("--type", choices=("dependencies", "calls", "inheritance", "all"),
                                default="dependencies", help="relationship projection")
            parser.add_argument("--summary", action="store_true", help="hide ranked and detail lists")
            parser.add_argument("--cycles", action="store_true", help="show cyclic components and evidence")
            parser.add_argument("--metrics", action="store_true", help="show connectivity and degree metrics")
            parser.add_argument("--topological", action="store_true",
                                help="include dependency-first ordering")
            parser.add_argument("--export", choices=("json", "mermaid", "dot"),
                                help="export a bounded induced graph")
            parser.add_argument("--node-limit", type=number, help="maximum export nodes (default: 100)")
            parser.add_argument("--subgraph", action="append", metavar="NODE",
                                help="include this module path or graph node ID (repeatable)")
        elif name == "impact":
            parser.add_argument("--file", required=True, help="changed module or relative file path")
            parser.add_argument("--depth", type=number, help="maximum reverse traversal depth")
        else:
            parser.add_argument("--source", required=True, help="source module or relative file path")
            parser.add_argument("--target", required=True, help="target module or relative file path")
            parser.add_argument("--reverse", action="store_true", help="follow incoming edges")


def validate_graph_options(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    if args.command != "graph":
        return
    if args.topological and args.type != "dependencies":
        parser.error("--topological requires the dependency projection")
    if args.export is None and (args.subgraph is not None or args.node_limit is not None):
        parser.error("--subgraph and --node-limit require --export")
    if args.json and args.export is not None:
        parser.error("Use either --json for a full report or --export for a bounded graph.")


def run_graph(
    args: argparse.Namespace, logger: logging.Logger, print_line: Callable[[str, str], None],
) -> int:
    from .graph.config import GraphConfig
    from .graph.engine import GraphEngine
    from .graph.exporter import diagram, select_export
    from .graph.impact_analyzer import ImpactAnalyzer, shortest_path
    from .models.graph import ImpactReport, PathReport
    from .reports.graph_report import graph_dashboard, impact_dashboard, path_dashboard, write_graph_json
    from .reports.report_generator import save_report

    logger.info("Analyzing repository for %s: %s", args.command, args.directory)
    engine = GraphEngine.from_repository(args.directory, exclusions=args.exclude, excluded_file=args.output)
    logger.info("Analyzed %d/%d Python files", engine.analysis.summary.analyzed,
                engine.analysis.summary.discovered)
    graph_type = args.type if args.command == "graph" else "dependencies"
    relationships = engine.relationships(graph_type)
    graph = relationships.graph
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    export_format = args.export if args.command == "graph" else None

    if export_format is not None:
        selection = None
        if args.subgraph is not None:
            selection = [value if graph.has_node(value) else engine.select_module(value)
                         for value in args.subgraph]
        config = GraphConfig() if args.node_limit is None else GraphConfig(args.node_limit)
        result = select_export(graph, graph_type, config, selection)
        if export_format in {"mermaid", "dot"}:
            def write(stream):
                for line in diagram(result, format=export_format):
                    stream.write(line + "\n")
            if args.output is not None:
                save_report(args.output, write, overwrite=args.overwrite)
            for line in diagram(result, format=export_format):
                print_line(line, encoding)
            if result.omitted_nodes:
                logger.warning("Export truncated by %d nodes.", result.omitted_nodes)
            return 0
    elif args.command == "graph":
        result = engine.report(graph_type, topological=args.topological)
        rows = graph_dashboard(result, graph, top=args.top, show_cycles=args.cycles,
                               show_metrics=args.metrics, summary_only=args.summary)
    elif args.command == "impact":
        change = ImpactAnalyzer().analyze(
            graph, engine.select_module(args.file), max_depth=args.depth,
            unresolved_imports=len(relationships.unresolved),
        )
        result = ImpactReport(engine.analysis.repository_name, change, engine.warnings)
        rows = impact_dashboard(result, graph, args.top)
    else:
        path = shortest_path(graph, engine.select_module(args.source),
                             engine.select_module(args.target), reverse=args.reverse)
        result = PathReport(engine.analysis.repository_name, path, engine.warnings)
        rows = path_dashboard(result, graph)

    if args.output is not None:
        save_report(args.output, lambda stream: write_graph_json(stream, result),
                    overwrite=args.overwrite)
    if args.json or export_format == "json":
        write_graph_json(sys.stdout, result)
    else:
        for line in rows:
            print_line(line, encoding)
    return 0
