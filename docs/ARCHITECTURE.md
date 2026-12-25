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

## Phase 2 · Code intelligence

```mermaid
flowchart LR
    CLI["NEXUS CLI"] --> D["Shared discovery and exclusions"]
    D --> Scan["Phase 1 file analyzer"]
    D --> Parser["Phase 2 bounded Python parser"]
    Parser --> Scope["Scoped AST traversal"]
    Scope --> Metrics["Symbols, imports, calls, complexity and quality"]
    Metrics --> Result["AnalysisResult"]
    Result --> Index["SymbolIndex for search"]
    Result --> JSON["Phase 2 dashboard and JSON"]
    Index --> JSON
```

| Component | Responsibility |
| --- | --- |
| `core/discovery.py` | Stream entries with shared root validation, exclusions and link handling |
| `analysis/engine.py`, `ast_parser.py`, `config.py` | Discover Python sources, parse one file at a time, apply budgets and aggregate records |
| `symbol_extractor.py` | Traverse definitions, definition headers and lexical scopes; extract names and signatures |
| `import_analyzer.py`, `call_extractor.py` | Describe syntactic bindings and call sites with explicit uncertainty |
| `complexity_analyzer.py`, `quality_analyzer.py` | Measure callable bodies and produce rule-based findings |
| `models/code_analysis.py`, `symbol_index.py` | Store results and index stable symbol records |
| `analysis_cli.py`, `reports/analysis_report.py` | Configure analysis/search and render a separate schema using shared report I/O |

The engine keeps one parsed file alive at a time. Memory grows with the largest individual AST plus the repository's structured results. Calls and imports remain records with source locations and scope IDs. Future dependency or call resolution can build on these records and preserve explicit unresolved cases.

## Phase 3 · Knowledge graph

```mermaid
flowchart LR
    A["AnalysisResult and optional lexical facts"] --> B["ModuleResolver"]
    B --> C["Dependencies, calls, inheritance, structure"]
    C --> D["DirectedGraph adjacency, reverse adjacency and evidence"]
    C --> U["Unresolved and external observations"]
    D --> E["BFS, DFS, SCC, Kahn, metrics"]
    E --> R["Graph reports"]
    U --> R
    D --> X["Bounded JSON, Mermaid and DOT exports"]
```

Graph construction consumes Phase 2's records without retaining an AST. Extra lexical facts are requested when a graph run creates the analysis and are excluded from Phase 2 JSON. Module dependencies point from importer to imported module. Reverse adjacency enables dependents and impact queries without rebuilding the graph. The default dependency projection contains only local modules. The combined projection adds file and symbol structure plus external module candidates.

Algorithms work against the directed graph independently of the CLI. Graph summaries describe observed relationships, with resolution status and source evidence. A future API can consume these dataclasses or the separate Phase 3 JSON schema. [Phase 3 guide](PHASE_3_GUIDE.md)

## Phase 4A · Local HTTP boundary

```mermaid
flowchart LR
    Client["Loopback client"] --> Guard["Host, peer, origin and size checks"]
    Guard --> Route["FastAPI routes and Pydantic contracts"]
    Route --> Registry["Temporary project registry"]
    Route --> Service["Budgeted synchronous services"]
    Service --> Engines["Existing scan, analysis and graph engines"]
    Engines --> Registry
    Registry --> Response["Paginated timestamped snapshots"]
```

`nexus/api/main.py` creates isolated application state. The registry owns approved roots, registrations and the last completed scan, analysis and graph projections. The services run the engines directly, and synchronous routes execute in worker threads under a bounded operation semaphore. The scan refresh invalidates all older results for that project. The analysis refresh invalidates graphs, and graph builds reuse the stored symbol and binding records. API routes serialize bounded excerpts with phase-specific Pydantic contracts. Existing CLI schemas and import paths remain separate.

The server validates the loopback peer, Host and Origin. It issues per-request identifiers and logs method, status, elapsed time and request ID. Workspace roots are provided by the server operator. Registry data is process-local and intentionally temporary. [Phase 4A guide](PHASE_4A_GUIDE.md)
