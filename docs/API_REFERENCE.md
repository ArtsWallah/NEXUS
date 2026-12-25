# NEXUS API v1 reference

Base URL for local development: `http://127.0.0.1:8000/api/v1`. All project identifiers are UUIDs. All file parameters are exact repository-relative paths. Use `Content-Type: application/json` for JSON requests. [PowerShell workflow](PHASE_4A_GUIDE.md)

## Common response shapes

- Health and version return small objects. Project registration and lookup return `ProjectView`, which contains the UUID, display name, workspace-relative path, timestamps, and workspace index.
- Repository, analysis and graph reads return `{"snapshot": {...}, "data": ...}`. Snapshot metadata has `revision`, `captured_at`, `freshness` and, for graph results, `analysis_revision` and `analysis_captured_at`. Freshness is `snapshot`. The filesystem may have changed after capture.
- A collection contains `items`, `total`, `offset`, `limit` and `next_offset`. Offset starts at zero. Default size is 50. General pages cap at 200 and graph pages cap at 50 unless changed in server settings.
- Errors use `code`, `message`, `request_id` and `details`. The `X-Request-ID` header is available on successes and errors. A 204 response has no body.
- Graph edge evidence carries `path`, `line`, `column`, `status`, `explanation` and `expression`. Each edge has `evidence_total` and `evidence_truncated`. Cycle previews may truncate members, paths and edges. Totals and `truncated` indicate what was omitted.

For the project-scoped tables, prepend `/projects/{project_id}` to each endpoint.

## Server and registrations

| Method | Endpoint | Request or query | Response |
| --- | --- | --- | --- |
| GET | `/health` | — | Health status and configured root count |
| GET | `/version` | — | API and package versions |
| POST | `/projects` | `name`, relative `path`, optional zero-based `workspace` | 201 and project metadata |
| GET | `/projects` | `offset`, `limit` | Paginated registrations |
| GET | `/projects/{project_id}` | — | One registration |
| DELETE | `/projects/{project_id}` | — | 204, clears registry state only |

## Repository intelligence

Run `POST /scan` first. Subsequent scan reads use its captured inventory.

| Method | Endpoint | Request or query | Response data |
| --- | --- | --- | --- |
| POST | `/scan` | Optional `exclusions`, `duplicates`, `max_text_bytes` | Scan summary and revision |
| GET | `/scan/summary` | — | File, directory, size and line totals, warning count, duration |
| GET | `/files` | Pagination | File metadata collection |
| GET | `/languages` | Pagination | Language counts, sizes and percentages |

## Code intelligence

Run `POST /analyze` first. It can run independently of the scan.

| Method | Endpoint | Request or query | Response data |
| --- | --- | --- | --- |
| POST | `/analyze` | Optional `exclusions`, `max_source_bytes`, `max_ast_nodes` | Analysis overview |
| GET | `/analysis/summary` | — | Analysis coverage, symbol and observation counts, duration |
| GET | `/functions` | Pagination, optional `file` | Functions and methods |
| GET | `/classes` | Pagination, optional `file` | Classes |
| GET | `/imports` | Pagination, optional `file` | Import observations with aliases, scopes and classifications |
| GET | `/complexity` | Pagination, optional `file` | Project aggregates and paginated ranked functions |
| GET | `/quality` | Pagination, optional `file` and `severity` | Maintainability findings |
| GET | `/symbols/search` | Pagination, `name`, `file`, `type`, `ignore_case`, `partial`, `qualified` | Symbol matches |

Search requires at least one selector. The three matching flags require a name. `type` accepts `function`, `class`, `method`, `static_method`, `class_method`, `variable` or `attribute`. Severity is `INFO`, `LOW`, `MEDIUM` or `HIGH`. With a file filter, complexity aggregates remain project-wide.

## Knowledge graph

Run analysis, then `POST /graph` for each projection you need. Graph types are `dependencies`, `calls` and `inheritance`. The default is dependencies. Impact and shortest paths always use dependencies. An absent projection returns 409.

| Method | Endpoint | Request or query | Response data |
| --- | --- | --- | --- |
| POST | `/graph` | Optional JSON `type` | Graph overview with analysis provenance |
| GET | `/graph/summary` | Optional `type` | Node, edge, cycle, uncertainty and coverage counts |
| GET | `/graph/nodes` | Pagination, optional `type` | Nodes and per-node degrees |
| GET | `/graph/edges` | Pagination, optional `type` | Edges and bounded evidence |
| GET | `/graph/unresolved` | Pagination, optional `type` | Unresolved, dynamic and ambiguous observations |
| GET | `/graph/cycles` | Pagination, optional `type` | Cyclic components and bounded evidence previews |
| GET | `/graph/metrics` | Optional `type` | Density, degree aggregates, connected component counts and isolated count |
| GET | `/graph/impact` | `file`, optional `depth`, pagination | Potential dependents with distances and paths |
| GET | `/graph/path` | `source`, `target`, optional `reverse` and `depth` | One shortest dependency path with evidence, or null when unobserved within depth |

Depth counts graph hops, starts at zero, and defaults to the server ceiling of 50. With a depth bound, impact counts and percentages describe the visited subset. Unresolved relationships may hide additional dependencies.

## Observed examples

After creating a project with `{"name":"Shop graph sample","path":"graph_sample","workspace":0}` and running analysis, `POST /graph` produced this dependency overview excerpt:

```json
{
  "type": "dependencies",
  "nodes": 13,
  "edges": 12,
  "cyclic_components": 1,
  "external_imports": 0,
  "unresolved_relationships": 0,
  "resolution_coverage_percent": 100.0
}
```

The shortest path from `main.py` to `shop/database.py` returned distance 3 and path `main.py → shop/checkout.py → shop/payment.py → shop/database.py`. The actual JSON uses stable module IDs such as `module:main.py`.

A schema error response looks like this. The request identifier is generated per request.

```json
{
  "code": "validation_error",
  "message": "Check the request body, identifier or query parameters.",
  "request_id": "<request-id>",
  "details": [{"location": "path.project_id", "reason": "uuid_parsing"}]
}
```

For exact property names and enums, use the generated `/openapi.json` or the Schemas section in `/docs`.
