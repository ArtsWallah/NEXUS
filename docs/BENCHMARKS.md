# Phase 1.5 scan benchmarks

Measured on December 20, 2026, on Windows 11 build 26300 with a 12th Gen Intel Core i3-1215U (8 logical CPUs reported by Python) and 64-bit CPython 3.14.5. The target Pentium E5700 and Windows 10 machine still needs its own measurements.

```powershell
python -m benchmarks.scan_benchmark
```

| Files | Duplicate detection | Median seconds | Files/s | Peak Python MiB |
| ---: | :--- | ---: | ---: | ---: |
| 100 | Off | 0.0906 | 1,103 | 0.171 |
| 100 | On | 0.1280 | 781 | 0.181 |
| 1,000 | Off | 0.6798 | 1,471 | 0.513 |
| 1,000 | On | 0.6420 | 1,558 | 0.576 |
| 5,000 | Off | 1.3810 | 3,620 | 1.966 |
| 5,000 | On | 2.9098 | 1,718 | 2.390 |

The script generates 27-byte Python files in folders of 100. Each set of four files has identical content, and all files have the same size. This makes every file a hash candidate when duplicate detection is enabled. The script checks the expected file and duplicate counts and removes each temporary repository when it finishes with that size.

Elapsed time is the median of three untraced scans per mode. Throughput divides the file count by that median before rounding. A separate scan with `tracemalloc` measures peak Python-tracked allocations, which exclude operating-system file cache and may differ from process memory. Fixture generation, cleanup, tree rendering and JSON output are outside the scan measurement.

At 5,000 files, duplicate detection took about 2.1 times as long and increased the Python-tracked peak by about 0.42 MiB. At 1,000 files, the duplicates-enabled median was slightly lower. The script measures the off mode first and does not flush the filesystem cache, so these small timing differences can reflect cache warmth and system activity. The results describe this synthetic workload on this machine. Larger text files, more varied sizes, slower storage and real repository layout will change the numbers.

## Phase 2 · Python code intelligence

Measured on December 20, 2026, on Windows 11 build 26300, Intel Core i3-1215U (8 logical CPUs reported), 64-bit CPython 3.14.5.

```powershell
python -m benchmarks.analysis_benchmark
```

| Files | Mode | Median seconds | Files/s | Peak Python MiB | Symbols |
| ---: | :--- | ---: | ---: | ---: | ---: |
| 10 | Phase 1 scan | 0.0019 | 5,185 | 0.136 | 0 |
| 10 | Phase 2 without complexity | 0.0072 | 1,394 | 0.190 | 60 |
| 10 | Phase 2 full | 0.0088 | 1,141 | 0.192 | 60 |
| 100 | Phase 1 scan | 0.0156 | 6,428 | 0.172 | 0 |
| 100 | Phase 2 without complexity | 0.0755 | 1,325 | 0.759 | 600 |
| 100 | Phase 2 full | 0.0828 | 1,208 | 0.780 | 600 |
| 500 | Phase 1 scan | 0.0641 | 7,802 | 0.337 | 0 |
| 500 | Phase 2 without complexity | 0.3397 | 1,472 | 3.302 | 3,000 |
| 500 | Phase 2 full | 0.4008 | 1,248 | 3.407 | 3,000 |

Each temporary module has an import, an assignment, a function, a class, methods, a nested function, and branching. Each mode ran once as a warm-up, then three times untraced with mode order rotated between trials. A separate `tracemalloc` run measured Python allocations. Counts were checked and fixtures were automatically removed. Repository generation, tree rendering, report serialization and cleanup are outside the measurements.

The complexity-enabled median increased by 0.0016 s, 0.0073 s and 0.0611 s respectively. This delta includes scoring and its associated quality and summary work. At 500 files, full analysis took about 6.3 times the Phase 1 scan time and retained symbol and finding records, which explains part of the higher allocation peak. These are synthetic, warm-cache measurements on the development host. A target-machine baseline is still pending.
