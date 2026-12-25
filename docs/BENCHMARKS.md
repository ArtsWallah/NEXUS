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

## Phase 3 ? Directed graph algorithms

Measured on Windows 11 build 26300 with a 12th Gen Intel Core i3-1215U, 8 logical CPUs reported, and 64-bit CPython 3.14.5. Run from the checkout:

```powershell
python -m benchmarks.graph_benchmark
```

The benchmark builds graphs directly from deterministic synthetic edge lists, without filesystem discovery or AST parsing. Sparse graphs use seed 2026. Each workload measures construction and then each operation independently, reporting the median of three untraced runs. A separate traced run measures peak Python allocations across graph construction and all operations. Graphs are discarded after each run. BFS and shortest path start at the first vertex. Impact traverses backward from the last vertex. DFS and SCC detection cover the whole graph.

| Nodes | Shape | Edges | Build ms | BFS ms | DFS ms | Cycles ms | Impact ms | Path ms | Peak MiB |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | chain | 99 | 0.31 | 0.20 | 0.20 | 0.24 | 0.24 | 0.44 | 0.110 |
| 100 | diamonds | 132 | 0.34 | 0.15 | 0.18 | 0.27 | 0.16 | 0.41 | 0.120 |
| 100 | sparse | 192 | 0.49 | 0.07 | 0.21 | 0.31 | 0.16 | 0.07 | 0.149 |
| 100 | cyclic | 109 | 0.28 | 0.12 | 0.16 | 0.60 | 0.15 | 0.28 | 0.113 |
| 100 | disconnected | 90 | 0.52 | 0.11 | 0.18 | 0.33 | 0.04 | 0.02 | 0.102 |
| 100 | hub | 99 | 0.30 | 0.01 | 0.17 | 0.21 | 0.19 | 0.04 | 0.113 |
| 1,000 | chain | 999 | 3.10 | 0.99 | 1.33 | 2.81 | 1.48 | 3.75 | 1.172 |
| 1,000 | diamonds | 1,332 | 18.73 | 2.08 | 6.65 | 7.93 | 3.98 | 4.74 | 1.287 |
| 1,000 | sparse | 1,970 | 13.06 | 2.92 | 2.15 | 6.56 | 3.24 | 1.90 | 1.565 |
| 1,000 | cyclic | 1,099 | 15.03 | 2.99 | 5.21 | 14.08 | 4.79 | 4.96 | 1.222 |
| 1,000 | disconnected | 900 | 3.70 | 0.06 | 2.88 | 3.69 | 0.08 | 0.03 | 1.090 |
| 1,000 | hub | 999 | 5.66 | 0.04 | 2.33 | 5.56 | 2.86 | 0.06 | 1.156 |
| 5,000 | chain | 4,999 | 42.27 | 9.01 | 18.67 | 18.68 | 32.13 | 28.71 | 6.567 |
| 5,000 | diamonds | 6,665 | 37.72 | 12.42 | 12.81 | 18.29 | 9.60 | 16.48 | 7.414 |
| 5,000 | sparse | 9,832 | 67.62 | 13.59 | 11.83 | 22.69 | 11.70 | 7.10 | 8.627 |
| 5,000 | cyclic | 5,499 | 38.90 | 21.15 | 18.89 | 58.69 | 14.72 | 23.38 | 6.932 |
| 5,000 | disconnected | 4,500 | 36.24 | 0.05 | 12.99 | 22.38 | 0.10 | 0.03 | 5.961 |
| 5,000 | hub | 4,999 | 20.49 | 0.03 | 9.09 | 13.85 | 9.95 | 0.04 | 6.681 |
| 10,000 | chain | 9,999 | 72.57 | 16.02 | 57.21 | 70.33 | 19.41 | 47.66 | 12.762 |
| 10,000 | diamonds | 13,332 | 61.40 | 18.50 | 22.44 | 42.77 | 24.92 | 36.94 | 13.965 |
| 10,000 | sparse | 19,664 | 119.42 | 31.74 | 43.24 | 56.58 | 32.16 | 24.88 | 16.741 |
| 10,000 | cyclic | 10,999 | 83.39 | 20.75 | 64.99 | 119.92 | 24.52 | 59.89 | 13.386 |
| 10,000 | disconnected | 9,000 | 173.77 | 0.05 | 39.10 | 40.10 | 0.08 | 0.02 | 11.439 |
| 10,000 | hub | 9,999 | 66.75 | 0.04 | 25.02 | 45.25 | 26.13 | 0.08 | 12.342 |

The 10,000-node sparse workload had the highest measured allocation peak at 16.741 MiB. The hub makes forward BFS short and reverse impact wide. The disconnected fixture makes shortest-path search terminate after examining one small component. Small timing differences are sensitive to host load. These measurements do not establish performance on the Pentium E5700 target.

## Phase 4A · Loopback API

Measured on Windows 11 build 26300 with Intel Core i3-1215U and 64-bit CPython 3.14.5. A real Uvicorn process served the bundled graph sample over HTTP on loopback. HTTPX reused one client connection. Each median represents seven requests after one warm-up. Time includes HTTP round trip and JSON generation. Each measured workflow refreshed scan and analysis before constructing a dependency graph, so the graph timing is for construction and publication. Reads reused snapshots.

| Operation | Median ms |
| --- | ---: |
| Scan refresh | 4.58 |
| Python analysis refresh | 8.43 |
| Dependency graph build | 3.09 |
| Languages page | 2.68 |
| Functions page (five items) | 2.25 |
| Classes page | 2.11 |
| Graph metrics | 2.20 |
| Cycle page | 2.40 |
| Impact query | 2.26 |
| Shortest path query | 2.13 |

The graph returned 13 modules, 12 dependencies and one cyclic component, matching the CLI. These are small warm-cache measurements on the development host, with no competing API clients. They do not predict performance on the Pentium E5700.
