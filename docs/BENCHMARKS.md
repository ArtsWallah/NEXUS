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
