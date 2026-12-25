# Project progress

## Phase 1 implemented

- Local repository inventory, iterative traversal, exclusions and link handling
- Language and file-type classification, streaming line analysis and per-file statuses
- Optional duplicate detection and logical recoverable-byte estimates
- Directory tree, terminal dashboard and schema-versioned JSON
- CLI exit codes, cancellation, overwrite protection and example repository
- Automated tests, setup instructions and the learning guides

## Phase 1.5 review and verification

- Bounded text reads by the file's initial byte size and added a warning for files that disappear while being analyzed. Added decoder boundary and output path regressions.
- Reduced redundant path processing and statistics passes. Tree indentation storage now grows one segment per active depth.
- Added `.ksh` classification and regressions for deep trees, language counts, duplicate storage, and deterministic output from repeated scans.
- Ran 25 tests on each of Python 3.11.9, 3.12.10, and 3.14.5 on Windows 11. Each run had 24 passes and one symbolic-link privilege skip. The junction test passed on all three versions.
- All 22 Python files parsed with Python 3.10 grammar. The bundled sample produced five files, three directories, seven physical lines, and one redundant copy (22 B). The CLI's JSON output matched the saved report.
- Recorded [benchmarks](BENCHMARKS.md) and added a [beginner walkthrough](PHASE_1_WALKTHROUGH.md).

Python 3.10.6 was unavailable on the development host. Run the test suite and benchmark on the target Windows 10 machine to confirm runtime compatibility and establish its own performance baseline.

## Phase 2 implemented

- Added one-pass-per-file Python AST parsing with resource budgets and sanitized warnings.
- Added symbols, imports, callable complexity, static quality findings, unresolved call sites and indexed search.
- Added `analyze` and `search`, separate versioned JSON, a [verified fixture](../examples/analysis_sample/README.md), a [beginner guide](PHASE_2_GUIDE.md) and [analysis benchmarks](BENCHMARKS.md).
- Ran 44 tests on Windows 11 with each of Python 3.11.9, 3.12.10 and 3.14.5. Each run passed 43 tests with one Windows symbolic-link privilege skip and zero failures. Verified the sample analysis and symbol search JSON.
- All 45 Python files passed a Python 3.10 grammar check. Python 3.10.6 target-machine runtime verification remains pending.

## Phase 3 implemented locally

- Added versioned dependency, inferred-call and inheritance relationships built from one Phase 2 analysis.
- Added forward and reverse traversal, cyclic components with evidence, potential impact, shortest paths, ordering, metrics and bounded visualization exports.
- Added the graph fixture, deterministic regression tests, beginner guides and benchmark measurements.
- Phase 3 ran 61 tests each on Windows 11 with Python 3.11.9, 3.12.10 and 3.14.5. Each run passed 60 tests and skipped the Windows symbolic-link privilege test. CLI and report smoke checks passed.
- Self-analysis found 46 module nodes and 108 internal dependencies in the NEXUS package, with no cyclic package components. The full checkout included the two-module cycle in the shop fixture.

## Phase 4A implemented locally

- Added an optional FastAPI server with request IDs, structured errors, OpenAPI, Swagger and ReDoc.
- Added approved workspace registration, bounded in-memory snapshots, direct engine services, and paginated scan, analysis and graph reads.
- Verified real loopback HTTP and Swagger browser rendering with the bundled shop fixture. Graph, impact and path results matched the CLI.
- Added backend tests and CI jobs while keeping a core check without site-packages.

## Future phases

- Backend lifecycle and storage work, authenticated deployment, dashboard integration and later retrieval
- Bug investigation, proposed fixes, tests and review workflows
- GitHub integration, orchestration and persistent memory
