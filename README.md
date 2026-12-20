# NEXUS

NEXUS is an offline repository and Python code intelligence engine. Phase 1 inventories repository languages, size, layout, and duplicate files. Phase 2 uses Python's AST to report code structure, imports, call sites, complexity, and maintainability indicators, with symbol search.

## Windows setup

Install or use an existing Python 3.10 or later interpreter. Open PowerShell in the project folder and check the interpreter with `python --version`. The source checkout runs directly with no package installation, network connection, or API credentials.

```powershell
cd "$env:USERPROFILE\Desktop\NEXUS"
python --version
python -m nexus --help
python -m nexus --version
```

The package metadata also supports installation via pip when a setuptools build environment is already available. Running from the checkout is the zero-setup offline option.

## Usage

```powershell
python -m nexus scan .
python -m nexus scan "C:\Projects\My App"
python -m nexus scan . --tree
python -m nexus scan . --tree --depth 3 --sizes
python -m nexus scan . --duplicates
python -m nexus scan . --json
python -m nexus scan . --output report.json
python -m nexus scan . --output report.json --overwrite
python -m nexus scan . --exclude custom_folder --exclude generated
python -m nexus scan . --verbose
python -m nexus scan examples/sample_repo --tree --duplicates --sizes
```

Depth zero shows only the tree root. Use `--ascii` with `--tree` to force ASCII branches. A terminal that cannot encode the Unicode branches automatically gets ASCII branches. Use `--max-text-bytes` to change the 2 MiB text-analysis limit. `--output` saves JSON and can be combined with `--json`, which reserves stdout for the JSON document. Progress and CLI errors go to stderr. Exit codes are 0 for a completed scan, 1 for a fatal I/O or scan error, 2 for invalid arguments, and 130 for cancellation. Per-entry warnings are included in the report and allow a scan to finish.

### Example result

The Windows fixture run covered 5 files, 3 subdirectories, and 137 bytes. It counted 7 physical lines, including 1 blank line, and found 1 redundant copy of 22 bytes. JavaScript and Python each had one file, so alphabetical tie-breaking selected JavaScript. Byte sizes depend on checkout line endings.

## Python code analysis

```powershell
python -m nexus analyze examples/analysis_sample
python -m nexus analyze examples/analysis_sample --functions --classes --imports
python -m nexus analyze examples/analysis_sample --complexity --quality --calls --top 5
python -m nexus analyze examples/analysis_sample --json --output analysis.json
python -m nexus search examples/analysis_sample --name Calculator --type class
python -m nexus search examples/analysis_sample --name "Calculator.subtotal" --qualified --file shop/pricing.py
```

The sample has four analyzed Python files, two classes, seven standalone functions, and five methods. The highest complexity is 12 and the default quality rules produce ten findings. The analyzer uses Python 3.10 grammar and reports syntax or resource failures per file. It analyzes imports and call sites without executing source. Phase 2 JSON uses a separate schema and preserves the Phase 1 scan schema. [Phase 2 guide](docs/PHASE_2_GUIDE.md)

## Architecture

The CLI passes options to `RepositoryScanner`, which uses `os.scandir`, filename classification, and bounded text reads to build a `ScanResult`. Optional duplicate detection hashes equal-size nonempty candidates. Both the directory tree and reports use the result without walking the repository again.

| Location | Purpose |
| --- | --- |
| `nexus/cli.py`, `nexus/__main__.py` | Command entry point, options and exit codes |
| `nexus/core/` | Scanning, classification, line analysis, duplicates and tree |
| `nexus/models/` | Typed metadata and statistics |
| `nexus/reports/` | Dashboard and schema-versioned JSON |
| `nexus/utils/` | Defaults, logging, path checks and formatting |
| `tests/`, `examples/`, `docs/` | Tests, example repository and walkthroughs |

## Tests

```powershell
python -m unittest discover -s tests -v
```

The tests use temporary directories. The symlink test may skip on Windows if the account lacks permission. Junction coverage runs on Windows when junction creation is available.

Phase 1.5 was tested on Windows 11 with Python 3.11.9, 3.12.10, and 3.14.5. The project also passed a Python 3.10 grammar check. Runtime testing on Python 3.10.6 is pending.

## Benchmarks

```powershell
python -m benchmarks.scan_benchmark
python -m benchmarks.analysis_benchmark
```

The benchmarks generate and clean up temporary repositories. See the [benchmark results](docs/BENCHMARKS.md) for Phase 1 scan modes and the Phase 2 analysis comparison.

## Metrics and limits

- Language percentages use all scanned regular files as the denominator, including unknown, skipped, and binary files. Primary programming language uses programming-file count with alphabetical tie-breaking. Classifications are heuristics based on names, extensions, and an initial binary sample.
- Physical line totals include files with successfully measured lines, including zero-length files. Nonblank lines can include comments and markup. Unavailable counts are `null` in JSON. Relative paths use forward slashes, sizes use bytes in JSON, and timestamps are UTC.
- Configurable exclusions match case-insensitive directory basenames. Defaults include `.git`, environment and dependency directories, caches, and build outputs. Links and Windows reparse points are skipped. Unreadable entries can make reported totals incomplete.
- Text counting supports UTF-8 and BOM-marked UTF-8, UTF-16 and UTF-32. Other encodings may yield warnings. Scans are single-threaded and keep metadata in memory. A scan of a changing repository is a best-effort inventory. File names and file hashes are included as metadata, so review a report before sharing it.
- Recoverable bytes are logical duplicate bytes. Hard links, compression, and filesystem allocation can change actual savings. Duplicate detection only reports paths.

## Learning and roadmap

Start with the [beginner walkthrough](docs/PHASE_1_WALKTHROUGH.md). The [Phase 1 guide](docs/PHASE_1_GUIDE.md), [architecture](docs/ARCHITECTURE.md), [DSA guide](docs/DSA_CONCEPTS.md), [exercises](docs/EXERCISES.md), and [progress tracker](docs/PROGRESS.md) cover setup and practice. Later phases may add semantic indexing, repository questions, knowledge graphs, testing and review workflows, and GitHub integration.

For Phase 2, read [ASTs from the beginning](docs/AST_EXPLAINED.md), [the NEXUS complexity formula](docs/COMPLEXITY_EXPLAINED.md), and [the exercises and interview questions](docs/PHASE_2_EXERCISES.md).

## Manual Git setup

Run these commands yourself when ready to create the first local commit.

```powershell
git init
git status --short
git add -- .gitignore pyproject.toml README.md nexus tests docs examples benchmarks
git diff --cached --stat
git diff --cached
git commit -m "Implement NEXUS Phase 1 repository intelligence"
```
