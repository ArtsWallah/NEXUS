# NEXUS

**Offline repository and Python code intelligence for developers.**

![Python 3.10 and later](https://img.shields.io/badge/python-3.10%2B-blue)
[![Python CI](https://github.com/ArtsWallah/NEXUS/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ArtsWallah/NEXUS/actions/workflows/ci.yml)

When you inherit an unfamiliar repository, basic questions about its layout, dependencies and complex code can take time to answer. NEXUS provides a local CLI to inventory a checkout and inspect Python structure without executing the source.

NEXUS is under active development as an Autonomous Software Engineering Intelligence Platform. **Phases 1 through 3 and the Phase 4A local backend are implemented in the development tree.** The CLI uses static analysis and the Python standard library. The HTTP API is optional. AI-assisted workflows are part of the project vision.

## What works today

| Feature | What you get |
| --- | --- |
| Repository inventory | Language and file counts, sizes, physical lines, directory trees and optional duplicate detection |
| Python code analysis | Definitions, parameters, imports, call sites, complexity and maintainability findings |
| Symbol search | Exact, partial, qualified and case-insensitive matches with file and symbol-kind filters |
| Knowledge graph | Python dependencies, inferred calls and inheritance, cycles, shortest paths, and potential change impact |
| Local REST API | Temporary project registrations, paginated snapshots and graph queries on localhost |
| Reports | Terminal summaries and versioned JSON with explicit overwrite protection |

```mermaid
flowchart LR
    CLI["NEXUS CLI"] --> Discovery["Shared repository discovery"]
    Discovery --> Scan["Repository scan"]
    Discovery --> AST["Bounded Python AST parsing"]
    AST --> Analysis["Symbols, imports, calls and quality"]
    Analysis --> Index["Symbol search"]
    Analysis --> Graph["Directed graphs and traversals"]
    Graph --> Reports
    Scan --> Reports["Terminal and versioned JSON"]
    Analysis --> Reports
    Index --> Reports
```

## Install and run

Use Python 3.10 or later and Git. Clone or open the checkout and run NEXUS directly from its root. No dependency installation is required for CLI use. After cloning, commands run offline in PowerShell or a Linux shell.

```console
git clone https://github.com/ArtsWallah/NEXUS.git
cd NEXUS
python --version
python -m nexus --help
```

If your shell exposes Python as `python3`, substitute that command. Quote repository paths containing spaces.

```console
python -m nexus scan examples/sample_repo --tree --duplicates
python -m nexus scan . --exclude generated --json
python -m nexus scan . --output report.json
python -m nexus analyze examples/analysis_sample --summary
python -m nexus analyze examples/analysis_sample --complexity --quality --calls --top 5
python -m nexus analyze examples/analysis_sample --json --output analysis.json
python -m nexus search examples/analysis_sample --name Calculator --type class
python -m nexus search examples/analysis_sample --name Calculator.subtotal --qualified --file shop/pricing.py
```

The scan fixture produced the following excerpt on Windows. File sizes can vary with checkout line endings.

```text
5 files | 3 subdirectories | 137 B
7 physical lines | 1 blank | 6 nonblank
Duplicates: 1 group | 1 redundant copy | 22 B recoverable
```

The shop analysis fixture produced these results.

```text
Python files 4 | analyzed 4 | failed 0 | skipped 0
Classes 2 | standalone functions 7 | methods 5 | async 1 | nested functions 2
Imports 6 | calls 18
Average 2.50 | maximum 12 | max nesting 6
Findings 10 | functions requiring review 2
```

Use `--overwrite` to replace an existing report. See the [Phase 1 walkthrough](docs/PHASE_1_WALKTHROUGH.md), [Phase 2 guide](docs/PHASE_2_GUIDE.md) and [architecture](docs/ARCHITECTURE.md) for configuration and interpretation.

## Explore a repository graph

```console
python -m nexus graph examples/graph_sample --cycles --metrics --topological
python -m nexus graph examples/graph_sample --type calls
python -m nexus graph examples/graph_sample --type inheritance
python -m nexus impact examples/graph_sample --file shop/database.py
python -m nexus path examples/graph_sample --source main.py --target shop/database.py
python -m nexus graph examples/graph_sample --export mermaid
```

The shop fixture has 13 modules, 12 internal dependencies and one cyclic component. A database change potentially affects five modules. The shortest observed path from main to database is three edges through checkout and payment. See the [Phase 3 guide](docs/PHASE_3_GUIDE.md), [graph theory](docs/GRAPH_THEORY.md), [algorithm dry runs](docs/GRAPH_ALGORITHMS.md) and [exercises](docs/PHASE_3_EXERCISES.md).

## Start the optional local API

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[backend,backend-test]"
$env:NEXUS_WORKSPACE_ROOTS = (Resolve-Path .\examples).Path
.\.venv\Scripts\python.exe -m uvicorn nexus.api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

Open `http://127.0.0.1:8000/docs` and register `graph_sample` with workspace index 0. Run analysis, then build its dependency graph. The unauthenticated API is loopback-only and keeps registrations and snapshots in process memory. [Phase 4A walkthrough](docs/PHASE_4A_GUIDE.md) · [API reference](docs/API_REFERENCE.md)

## Technology and layout

NEXUS uses Python, including `argparse`, `pathlib`, `ast`, `dataclasses`, `hashlib`, `json` and `unittest`. GitHub Actions runs CI.

| Path | Role |
| --- | --- |
| `nexus/core/` | Shared discovery, scanner, file analysis, duplicate detection and trees |
| `nexus/analysis/` | Python AST analysis, complexity, quality checks and symbol search |
| `nexus/graph/` | Relationship resolution, directed graph algorithms, metrics and exports |
| `nexus/api/` | FastAPI routes, validation, registry, snapshot services and request limits |
| `nexus/models/`, `nexus/reports/` | Result models, dashboards and JSON serialization |
| `tests/`, `examples/` | Tests and bundled fixtures |
| `benchmarks/`, `docs/` | Benchmark scripts, measured results and learning material |

## Tests and performance

```console
python -m unittest discover -s tests -v
python -S .github/scripts/verify_cli.py
python -m benchmarks.scan_benchmark
python -m benchmarks.analysis_benchmark
python -m benchmarks.graph_benchmark
```

The test suite includes Windows junction coverage. Its symbolic-link test may skip when the account lacks creation privileges. CI covers Python 3.10–3.14 on Linux and Python 3.10 and 3.14 on Windows.

Run the full suite with `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` after installing the backend extras. CI checks the core CLI without site-packages and runs API tests separately.

Measured on **Windows 11 build 26300, Intel Core i3-1215U, 8 logical CPUs, and 64-bit Python 3.14.5**. Times are medians and memory is peak Python-tracked allocation from separate runs.

| Synthetic workload | Median seconds | Peak Python MiB |
| --- | ---: | ---: |
| 5,000 files, scan only | 1.3810 | 1.966 |
| 5,000 files, scan with duplicates | 2.9098 | 2.390 |
| 500 Python files, full AST analysis | 0.4008 | 3.407 |

See [benchmark results and methodology](docs/BENCHMARKS.md) for fixture sizes, comparability and all measured rows.

## Roadmap and limits

- **Phase 4B planned:** extend the backend lifecycle and deployment model.
- **Phase 5 planned:** dashboard for exploring repositories.
- **Longer term:** retrieval, LLM integrations, and assisted engineering workflows.

Import classifications depend on repository layout and interpreter metadata. Call and inheritance edges are conservative static inferences, and runtime targets may differ. Quality findings are indicators to review. Resource budgets limit individual source analyses, and retained metadata scales with the repository. A specific Windows 10 / Python 3.10.6 deployment still needs its own runtime and performance check.

## Contribute

Use `develop` for integration work and `main` for stable checkpoints. Before opening a pull request, run the tests and use redacted, synthetic examples. See [contribution guidelines](CONTRIBUTING.md), the [Git guide](docs/GIT_GUIDE.md), [security reporting](SECURITY.md) and the [changelog](CHANGELOG.md).

Maintained by [ArtsWallah](https://github.com/ArtsWallah).

The Phase 2 package and CLI share version `0.2.0`. See the changelog for milestone and publication status.
