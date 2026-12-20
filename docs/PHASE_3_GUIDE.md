# Phase 3 · Knowledge Graph Engine

Phase 3 connects the modules, functions, methods and classes discovered by Phase 2. It can answer which files a module imports, which files might be affected by a change, and where an observed cycle occurs.

## Try the features

```powershell
python -m nexus graph examples/graph_sample --summary
python -m nexus graph examples/graph_sample --type dependencies --cycles --metrics --topological
python -m nexus graph examples/graph_sample --type calls --top 10
python -m nexus graph examples/graph_sample --type inheritance
python -m nexus graph examples/graph_sample --type all --json --output graph.json
python -m nexus impact examples/graph_sample --file shop/database.py --depth 3
python -m nexus path examples/graph_sample --source main.py --target shop/database.py
python -m nexus path examples/graph_sample --source shop/database.py --target main.py --reverse
python -m nexus graph examples/graph_sample --export mermaid --node-limit 15
python -m nexus graph examples/graph_sample --export dot --output graph.dot
python -m nexus graph examples/graph_sample --export json --subgraph main.py --subgraph shop/checkout.py
```

Graph commands support `--exclude`, `--verbose`, `--output` and `--overwrite`. Module queries accept a repository-relative file path, a unique dotted module name or its stable ID. They reject missing or ambiguous selectors. Graph, impact and path JSON use schema version 1 with distinct report kinds. `--json` returns the full report. `--export` writes a bounded induced subgraph in the requested format and defaults to 100 selected vertices. Truncation is reported in the exported data or diagram. A section in a terminal report is limited by `--top`.

## Follow the records

```mermaid
flowchart LR
    Repo["Python checkout"] --> Analysis["Phase 2 analysis, one AST per file"]
    Analysis --> Resolver["Module and scope indexes"]
    Resolver --> Relations["Relationship projections and uncertain observations"]
    Relations --> Graph["Directed forward and reverse adjacency"]
    Graph --> Algorithms["Traversal, paths, cycles and metrics"]
    Algorithms --> Report["Terminal and JSON"]
    Graph --> Export["Bounded Mermaid, DOT or JSON"]
```

1. `GraphEngine.from_repository()` requests Phase 2 records and structural binding facts. The existing AST walk collects assignments, parameters and scopes without parsing again. These additional facts stay out of Phase 2 JSON.
2. `ModuleResolver` indexes module paths, package initializers, scoped imports and symbols. It reuses Phase 2 naming and import metadata.
3. `relations.py` builds one of the dependency, call or inheritance projections. The combined projection also connects modules to files with `CONTAINS`, adds `DEFINES` edges, and includes external module candidates. Local dependency queries use the dependency projection.
4. `DirectedGraph` stores shared endpoints in forward and reverse neighbor sets. Typed edges preserve multiple source locations. `traversal.py`, `cycle_detector.py`, `impact_analyzer.py` and `metrics.py` compute results. `exporter.py` generates safe diagram IDs and encodes label text.
5. `graph_cli.py` routes commands to shared JSON and overwrite handling. `graph_report.py` displays results. The scanner, analysis and search report schemas keep their existing shape.

```python
from nexus.analysis.engine import AnalysisEngine
from nexus.graph.engine import GraphEngine

facts = AnalysisEngine().analyze("examples/graph_sample", collect_bindings=True)
engine = GraphEngine(facts)
print(engine.direct_dependencies("shop.checkout"))
print(engine.transitive_dependencies("shop.database", reverse=True))
report = engine.report("inheritance")
child = next(node.id for node in report.nodes if node.label == "PaymentLogger")
print(engine.class_lineage(child).parents)
```

`engine.relationships("calls").graph` exposes adjacency, edge evidence, nodes, and induced subgraphs. `ImpactResult.path_to()` reconstructs an importer-to-changed-module path on demand. Hand-built Phase 2 records without binding facts support module relationships. Call and class resolution stays conservative when those facts are absent.

## Interpret the graph

- **Resolved** module imports have exactly one unambiguous path matching the declared module. **Inferred** edges include submodule imports, named calls, inheritance and external module candidates. Other observations stay **ambiguous**, **unresolved**, or **dynamic** and do not become edges. Explicitly imported and built-in external base names are recorded separately from local class edges.
- Naming assumes the repository root and conventional `src/` placement. Namespace directories are candidates without their own file vertices. Collisions such as a stub and implementation both matching a module stay ambiguous. Local matches take precedence over standard-library names. Wildcards and re-exports are not followed to arbitrary declarations. Package imports represent the declared module, so a missing member may still have a known package target.
- Scope resolution treats parameters, assignments, duplicate definitions, conflicting imports, and explicit attribute writes as possible blockers. `self` or `cls` resolution requires a suitable receiver parameter and a method on the same class. Runtime dispatch, imported module re-exports, monkey patching across files, inherited method lookup, import hooks, and dynamic `sys.path` are outside the model. Counts are observed source sites. A node with no incoming static call remains potentially callable.
- Density excludes self-loops and uses distinct endpoint pairs. Coverage divides local resolved or inferred observations by local observations plus unresolved and external observations, excluding structural edges. In the impact percentage, the denominator includes all discovered eligible local modules, including the changed module and skipped files. An impact traversal does not count the changed node even if it is cyclic.
- The maximum inheritance depth is the longest observed local chain. Cycles make it unavailable. Unresolved parents can hide additional depth. An import cycle is evidence to inspect, and the graph has no project health score.

For debugging, compare a JSON evidence path, line and column with the original import or call. Use the small fixture and `--subgraph` to isolate a case. Review the [sample expectations](../examples/graph_sample/README.md), [graph theory](GRAPH_THEORY.md), and [algorithm dry runs](GRAPH_ALGORITHMS.md).
