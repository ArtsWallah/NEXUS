# Architecture

The core package consumes local filesystem paths and returns dataclasses. CLI-specific decisions stay in the entry point, which makes the scanner reusable in later integrations.

```mermaid
flowchart TD
    CLI["CLI and options"] --> Scanner["RepositoryScanner"]
    Scanner --> FS["Local filesystem"]
    Scanner --> Analyzer["FileAnalyzer"]
    Analyzer --> Detector["LanguageDetector"]
    Scanner --> Duplicate["DuplicateDetector when enabled"]
    Scanner --> Result["ScanResult"]
    Result --> Tree["TreeBuilder"]
    Result --> Reports["Dashboard and JSON writer"]
    Tree --> Reports
```

| Module | Responsibility |
| --- | --- |
| `scanner.py` | Validate root, enumerate entries, handle exclusions and aggregate metrics |
| `language_detector.py` | Assign initial language and category by filename |
| `file_analyzer.py` | Analyze line counts and preserve per-file status |
| `duplicate_detector.py` | Group equal-size nonempty files by digest |
| `tree_builder.py` | Index children and yield sorted tree lines |
| `repository.py` | Define the result, file metadata, warnings and aggregates |
| `report_generator.py` | Write a dashboard or JSON and handle report creation |
| `cli.py` | Parse flags, handle cancellation and route output |

```mermaid
sequenceDiagram
    participant User
    participant CLI
    participant Scanner
    participant Report
    User->>CLI: scan directory with flags
    CLI->>Scanner: scan(path, options)
    Scanner-->>CLI: ScanResult
    opt Output path supplied
        CLI->>Report: save JSON
    end
    CLI->>Report: render stdout
    Report-->>User: dashboard or JSON
```

Iteration with one open directory enumerator avoids recursion limits and a stack of open directory handles. Each file has one metadata record. Trees build a temporary child index up to the selected depth. JSON encodes metadata incrementally so the writer can avoid a second full copy of the model. Optional duplicate detection adds a candidate index and only reads files whose sizes match another file.

All paths in metadata use repository-relative forward slashes. The selected output file is excluded before analysis. Reports default to exclusive creation. With overwrite enabled, a temporary sibling is written first and then atomically replaces the destination. The scan is a best-effort view of a changing filesystem.

Later integrations can consume `ScanResult` from Python or schema-versioned JSON. Future work can add a persistent index or analysis providers behind the CLI boundary. Phase 1 keeps the on-disk repository read-only during scanning and writes a report only when the caller supplies a destination.
