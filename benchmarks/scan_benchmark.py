"""Benchmark scan time and Python allocation peaks on small synthetic files."""
import argparse
import os
import platform
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
import tracemalloc

from nexus.core.scanner import RepositoryScanner
from nexus.models.repository import ScanResult


def generate(root: Path, count: int) -> None:
    """Create equal-size candidate files in groups of four identical files."""
    for index in range(count):
        folder = root / f"batch-{index // 100:03}"
        if index % 100 == 0:
            folder.mkdir()
        content = f"# Example {index // 4:05}\n\nvalue = 1\n".encode("ascii")
        (folder / f"file-{index:05}.py").write_bytes(content)


def measure(
    scanner: RepositoryScanner, root: Path, count: int, duplicates: bool, repeats: int,
) -> tuple[float, float]:
    """Time untraced runs and take a separate traced allocation measurement."""
    timings = []
    for _ in range(repeats):
        start = perf_counter()
        result = scanner.scan(root, duplicates=duplicates)
        timings.append(perf_counter() - start)
        check_result(result, count, duplicates)
        del result
    tracemalloc.start()
    try:
        result = scanner.scan(root, duplicates=duplicates)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    check_result(result, count, duplicates)
    return median(timings), peak / (1024 * 1024)


def check_result(result: ScanResult, count: int, duplicates: bool) -> None:
    """Verify that each run processes the expected workload."""
    expected_copies = count * 3 // 4 if duplicates else None
    if (result.stats.total_files != count or result.stats.analyzed_files != count
            or result.warnings or result.redundant_copies != expected_copies):
        raise RuntimeError("Benchmark scan did not match the generated fixture.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3, help="untraced timing scans per mode")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")

    print(f"{platform.platform()} | Python {platform.python_version()}")
    print(f"{platform.processor() or platform.machine()} | {os.cpu_count()} logical CPUs")
    print(f"{args.repeats} untraced timing runs per mode, plus one traced run")
    print("| Files | Duplicates | Median seconds | Files/s | Peak Python MiB |")
    print("| ---: | :--- | ---: | ---: | ---: |")
    scanner = RepositoryScanner()
    for count in (100, 1_000, 5_000):
        with TemporaryDirectory(prefix="nexus-benchmark-") as fixture:
            root = Path(fixture)
            generate(root, count)
            for duplicates in (False, True):
                elapsed, peak = measure(scanner, root, count, duplicates, args.repeats)
                mode = "On" if duplicates else "Off"
                print(f"| {count:,} | {mode} | {elapsed:.4f} | {count / elapsed:,.0f} | {peak:.3f} |",
                      flush=True)


if __name__ == "__main__":
    main()
