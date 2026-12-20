"""Compare Phase 1 scan and Phase 2 analysis on generated Python fixtures."""
import argparse
import os
import platform
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc

from nexus.analysis.config import AnalysisConfig
from nexus.analysis.engine import AnalysisEngine
from nexus.core.scanner import RepositoryScanner
from nexus.models.code_analysis import AnalysisResult
from nexus.models.repository import ScanResult


SOURCE = '''from math import floor

RATE = 2

def normalize(value: float) -> int:
    """Normalize a value to a positive integer."""
    return floor(value) if value > 0 else 0

class Calculator:
    """Calculate a total."""

    @staticmethod
    def eligible(value: int) -> bool:
        return value > 0 and value % RATE == 0

    def total(self, values: list[int]) -> int:
        def adjusted(value: int) -> int:
            return value * RATE

        result = 0
        for value in values:
            if self.eligible(value):
                result += adjusted(value)
        return result
'''


def measure_memory(
    run: Callable[[], AnalysisResult | ScanResult], expected: int,
) -> tuple[float, int]:
    tracemalloc.start()
    try:
        result = run()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if isinstance(result, AnalysisResult):
        symbols = sum(len(file.symbols) for file in result.files)
        if result.summary.analyzed != expected or result.warnings or symbols != 6 * expected:
            raise RuntimeError("Incorrect analysis workload")
    else:
        symbols = 0
        if result.stats.total_files != expected or result.warnings:
            raise RuntimeError("Incorrect scan workload")
    return peak / (1024 * 1024), symbols


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3, help="untraced timing runs per mode")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    print(f"{platform.platform()} | Python {platform.python_version()}")
    print(f"{platform.processor() or platform.machine()} | {os.cpu_count()} logical CPUs")
    print(f"{args.repeats} timed runs and one allocation run per mode")
    print("| Files | Mode | Median seconds | Files/s | Peak Python MiB | Symbols |")
    print("| ---: | :--- | ---: | ---: | ---: | ---: |")
    config = AnalysisConfig()
    scanner = RepositoryScanner()
    full = AnalysisEngine(config)
    without_complexity = AnalysisEngine(replace(config, measure_complexity=False))
    for count in (10, 100, 500):
        with TemporaryDirectory(prefix="nexus-analysis-benchmark-") as fixture:
            root = Path(fixture)
            for number in range(count):
                (root / f"module_{number:04}.py").write_text(SOURCE, encoding="utf-8")
            modes = (
                ("Phase 1 scan", lambda: scanner.scan(root)),
                ("Phase 2 without complexity", lambda: without_complexity.analyze(root)),
                ("Phase 2 full", lambda: full.analyze(root)),
            )
            timings: dict[str, list[float]] = {name: [] for name, _ in modes}
            for _, run in modes:
                run()
            for trial in range(args.repeats):
                offset = trial % len(modes)
                for name, run in modes[offset:] + modes[:offset]:
                    start = perf_counter()
                    run()
                    timings[name].append(perf_counter() - start)
            times = {name: median(samples) for name, samples in timings.items()}
            for name, run in modes:
                elapsed = times[name]
                peak, symbols = measure_memory(run, count)
                print(f"| {count} | {name} | {elapsed:.4f} | {count / elapsed:,.0f} | "
                      f"{peak:.3f} | {symbols:,} |", flush=True)
            delta = times["Phase 2 full"] - times["Phase 2 without complexity"]
            print(f"Complexity-enabled median delta ({count} files): {delta:+.4f} s", flush=True)


if __name__ == "__main__":
    main()
