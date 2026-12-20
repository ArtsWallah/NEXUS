# Phase 2 guide · Code Intelligence Engine

Phase 2 builds a structured inventory of Python definitions, imports, call sites and maintainability indicators. It uses the standard library and works locally.

## Run the features

From the NEXUS checkout:

```powershell
python -m nexus analyze examples/analysis_sample
python -m nexus analyze examples/analysis_sample --summary
python -m nexus analyze examples/analysis_sample --functions --classes
python -m nexus analyze examples/analysis_sample --imports --calls --top 10
python -m nexus analyze examples/analysis_sample --complexity --quality --top 5
python -m nexus analyze examples/analysis_sample --json --output analysis.json
python -m nexus analyze . --exclude generated --verbose
python -m nexus analyze examples/analysis_sample --file shop/pricing.py --quality
python -m nexus search examples/analysis_sample --name Calculator
python -m nexus search . --name login --type function
python -m nexus search examples/analysis_sample --name calculator --ignore-case --partial
python -m nexus search examples/analysis_sample --name Calculator.subtotal --qualified --type method
python -m nexus search examples/analysis_sample --file shop/pricing.py --type class --json
```

`--top` limits terminal rows per section. JSON includes complete records for the selected files or matches. With no section flags, the analysis dashboard shows structure, documentation coverage, complexity and quality totals. Add `--quality` for line-by-line findings. Section switches affect terminal display. The file filter accepts an exact path relative to the analyzed directory and accepts either slash style. Import classification still sees the full inventory. Use `--type` with `search` to filter by definition or assignment kind. With no matches, search reports zero matches and exits successfully. Use `--overwrite` to replace an existing report. Exit codes follow Phase 1: 0 for a completed run, 1 for a fatal error, 2 for argument errors, and 130 for cancellation. Per-file failures are in report warnings and allow the rest of the run to complete.

Adjust the defaults with `--max-source-bytes` (524288), `--max-ast-nodes` (40000), `--function-lines` (50), `--parameters` (5), `--nesting` (4), `--quality-complexity` (10), `--file-lines` (500), and `--complexity-bands` (5,10,20). A threshold is exceeded only when the measure is greater than its limit.

## Follow one file through the pipeline

1. `cli.py` registers the Phase 2 flags through `analysis_cli.py`. The Phase 2 handler loads the engine when requested.
2. `core/discovery.py` walks the repository using the same exclusions, path validation and link policy as Phase 1. `AnalysisEngine.analyze()` keeps `.py`, `.pyw` and `.pyi` files and discovers candidate importable modules.
3. `PythonASTParser.parse()` reads a bounded byte snapshot, uses `tokenize.detect_encoding()` for a BOM or coding cookie, and calls `ast.parse()` with Python 3.10 grammar. The node budget is checked after parsing. Syntax, encoding, I/O and parser resource errors become file-level statuses. Empty source is valid.
4. `SymbolExtractor.walk()` yields AST nodes and lexical scope. The engine uses the same tree for symbols, imports, calls and quality. Complexity uses a separate traversal over each callable's own body and skips nested definitions. Its metric feeds the complexity-based quality rules.
5. When that file finishes, only its dataclasses remain. The engine aggregates counts, then `analysis_report.py` produces a dashboard or streams a versioned JSON document. `SymbolIndex` can index the existing dataclasses for repeated searches without walking or parsing files again.

```mermaid
flowchart LR
    CLI["analyze or search"] --> Discovery["Shared repository discovery"]
    Discovery --> Parser["Bounded read and one ast.parse per file"]
    Parser --> Walker["Scope-aware traversal"]
    Walker --> Records["Symbols, imports, calls, metrics and findings"]
    Records --> Dashboard["Dashboard or versioned JSON"]
    Records --> Index["SymbolIndex"]
    Index --> Search["Search results"]
```

## Read the records

- A symbol ID includes relative path, definition or binding position, kind and name. It distinguishes repeated definitions and is stable for unchanged input. Moving a definition changes the ID. Columns are AST zero-based UTF-8 byte offsets. Line numbers are one-based and the physical span uses the definition line through the inclusive end, excluding preceding decorators.
- Parameters include `self`, `cls`, and the variadics. Return annotations, inheritance and decorators use structural names. Literals are withheld, docstrings become presence flags, and expressions outside supported shapes get a placeholder. Module and class variable entries describe assignment targets and can repeat when a name is reassigned.
- Standalone functions include nested functions and exclude methods. The async count includes named async methods. Documentation coverage uses syntactically public names and excludes private scopes, nested callables, and dunder names. Public methods contribute to public-callable coverage. The JSON complexity summary includes IDs of the ten highest-ranked callables.
- An import row represents one imported name or wildcard. Local discovery uses the repository root and a conventional `src/` layout. A root with an initializer is treated as a package named after its directory when that name is a valid identifier. Local module paths take precedence over the interpreter's `sys.stdlib_module_names` and carry a shadowing flag when applicable. Missing relative modules and missing dotted modules under a known local top-level name are unresolved. Unknown absolute roots are probable third-party. For `from pkg import thing`, classification concerns `pkg`, since `thing` may be a name or a submodule.
- A call record is a syntactic site. A dotted receiver with an `import` binding visible in its lexical scope can be labeled module-qualified. A different dotted receiver is labeled a method-shaped call. Rebinding, dynamic dispatch, wildcard imports, and runtime import paths remain ambiguous. All static names have unresolved runtime targets.
- A finding provides a rule, severity, relative path, line, scope, explanation and suggestion. Quality rules use syntax and thresholds, so inspect the code before deciding whether to change it. Duplicate import detection compares whole statements in the same scope.

`scan --json` retains the Phase 1 shape. Phase 2 JSON has its own schema version 1 with `report_kind` equal to `python_analysis` or `symbol_search`. Analysis contains per-file status, symbols, imports, calls and findings. Only duration is timing-dependent. Host standard-library metadata can also change import classifications across interpreter versions.

## Reuse a result in Python

```python
from nexus.analysis.engine import AnalysisEngine
from nexus.analysis.symbol_index import SymbolIndex

result = AnalysisEngine().analyze("examples/analysis_sample")
index = SymbolIndex(symbol for file in result.files for symbol in file.symbols)
for item in index.search("Calculator.subtotal", qualified=True):
    print(item.path, item.line, item.complexity.score)
```

For S symbols, index construction sorts in O(S log S) comparisons and stores O(S) record references, plus the characters in name keys. Exact, case-insensitive exact, qualified, file, class and function lookups use expected O(1) dictionary access plus the cost of hashing the key and returning the matches. Combined filters check the smallest applicable bucket. Partial search checks every candidate in its file or kind bucket, or all S names when no such filter is present. Substring work also depends on name and query length.

## Debug safely

Start with `--file` and `--json` to check one file's records. Compare a reported line and scope with the Python source. To step through the engine, run `python -m pdb -m nexus analyze examples/analysis_sample --file shop/pricing.py`, set a breakpoint on the call to `self.parser.parse` in `nexus/analysis/engine.py`, and continue. Use `p relative` and `p parsed.status` after the parser returns. Run the full suite with `python -m unittest discover -s tests -v`.

Static parsing is not complete isolation against maliciously constructed inputs. Byte and node limits reduce the expected work, but the parser must allocate a tree before the node limit can be checked and runs inside the NEXUS process. Repository analysis imports no analyzed modules and executes no source. File changes during discovery and reading are detected on a best-effort basis.
