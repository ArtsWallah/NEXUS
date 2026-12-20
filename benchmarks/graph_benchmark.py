"""Benchmark directed graph operations independently from AST analysis."""
import argparse
import os
import platform
import random
from collections.abc import Iterable
from statistics import median
from time import perf_counter
import tracemalloc

from nexus.graph.cycle_detector import cycles
from nexus.graph.directed_graph import DirectedGraph
from nexus.graph.impact_analyzer import ImpactAnalyzer, shortest_path
from nexus.graph.traversal import bfs, dfs
from nexus.models.graph import GraphNode

SHAPES = ("chain", "diamonds", "sparse", "cyclic", "disconnected", "hub")


def edges(count: int, shape: str) -> Iterable[tuple[int, int]]:
    if shape == "hub":
        yield from ((index, count - 1) for index in range(count - 1))
    elif shape == "diamonds":
        end = 0
        for index in range(0, count - 3, 3):
            yield index, index + 1
            yield index, index + 2
            yield index + 1, index + 3
            yield index + 2, index + 3
            end = index + 3
        yield from ((index, index + 1) for index in range(end, count - 1))
    elif shape == "sparse":
        rng = random.Random(2026)
        for index in range(count - 1):
            for _ in range(2):
                yield index, rng.randrange(index + 1, min(count, index + 31))
    else:
        for index in range(count - 1):
            if shape == "disconnected" and index % 10 == 9:
                continue
            yield index, index + 1
        if shape == "cyclic":
            for index in range(0, count - 9, 10):
                yield index + 9, index


def build(count: int, shape: str) -> DirectedGraph:
    graph = DirectedGraph()
    ids = [f"n{number:05d}" for number in range(count)]
    for identifier in ids:
        graph.add_node(GraphNode(identifier, identifier))
    for source, target in edges(count, shape):
        graph.add_edge(ids[source], ids[target])
    return graph


def sample(count: int, shape: str) -> tuple[list[float], int]:
    elapsed = []
    started = perf_counter()
    graph = build(count, shape)
    elapsed.append(perf_counter() - started)
    source, target = "n00000", f"n{count - 1:05d}"
    for run in (
        lambda: bfs(graph, source),
        lambda: dfs(graph),
        lambda: cycles(graph),
        lambda: ImpactAnalyzer().analyze(graph, target),
        lambda: shortest_path(graph, source, target),
    ):
        started = perf_counter()
        run()
        elapsed.append(perf_counter() - started)
    if graph.node_count != count:
        raise RuntimeError("Invalid synthetic workload.")
    return elapsed, graph.edge_count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    print(f"{platform.platform()} | Python {platform.python_version()}")
    print(f"{platform.processor() or platform.machine()} | {os.cpu_count()} logical CPUs")
    print(f"Median of {args.repeats} untraced runs and one separate allocation run")
    print("| Nodes | Shape | Edges | Build ms | BFS ms | DFS ms | Cycles ms | Impact ms | Path ms | Peak MiB |")
    print("| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for count in (100, 1000, 5000, 10000):
        for shape in SHAPES:
            timings = [sample(count, shape)[0] for _ in range(args.repeats)]
            tracemalloc.start()
            try:
                _, edge_count = sample(count, shape)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            values = [f"{median(column) * 1000:.2f}" for column in zip(*timings)]
            print(f"| {count:,} | {shape} | {edge_count:,} | "
                  + " | ".join(values) + f" | {peak / 1024**2:.3f} |", flush=True)


if __name__ == "__main__":
    main()
