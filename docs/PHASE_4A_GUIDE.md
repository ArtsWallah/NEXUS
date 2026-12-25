# Phase 4A · FastAPI backend foundation

The local API exposes the existing scanner, AST analysis and graph algorithms over HTTP. It uses the same result models and calls those engines directly.

## Windows setup and complete workflow

Run the following in PowerShell from the NEXUS checkout. A virtual environment keeps backend packages separate from your base Python. The scanner CLI can still run from the checkout without the extras.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[backend,backend-test]"
$env:NEXUS_WORKSPACE_ROOTS = (Resolve-Path .\examples).Path
.\.venv\Scripts\python.exe -m uvicorn nexus.api.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

Open `http://127.0.0.1:8000/docs` for Swagger, `/redoc` for ReDoc, or `/openapi.json` for the schema. FastAPI's browser documentation uses its standard CDN assets. API requests and the raw OpenAPI schema work locally after dependencies are installed. Add `--reload` for development if useful. Reloading restarts the application and clears registrations.

In a second PowerShell window:

```powershell
$api = 'http://127.0.0.1:8000/api/v1'
$body = @{ name = 'Shop graph sample'; path = 'graph_sample'; workspace = 0 } | ConvertTo-Json
$p = Invoke-RestMethod "$api/projects" -Method Post -ContentType 'application/json' -Body $body
$url = "$api/projects/$($p.id)"
Invoke-RestMethod "$url/scan" -Method Post
(Invoke-RestMethod "$url/languages").data.items
Invoke-RestMethod "$url/analyze" -Method Post
(Invoke-RestMethod "$url/functions?limit=5").data.items
(Invoke-RestMethod "$url/classes").data.items
(Invoke-RestMethod "$url/graph" -Method Post).data
(Invoke-RestMethod "$url/graph/metrics").data
(Invoke-RestMethod "$url/graph/cycles").data.items
(Invoke-RestMethod "$url/graph/impact?file=shop%2Fdatabase.py").data
(Invoke-RestMethod "$url/graph/path?source=main.py&target=shop%2Fdatabase.py").data
```

The dependency graph reports 13 nodes, 12 edges and one cyclic component. The database impact has two direct and three indirect dependents. The path from main to database has three hops through checkout and payment. Use `DELETE /projects/{project_id}` to unregister the sample. Stop the local server with Ctrl+C.

## Read the code

- **FastAPI** matches an HTTP verb and route to a Python function. In `routes/scan.py`, the decorator `@router.get("/files", response_model=SnapshotView[Collection[FileMetadata]])` registers a GET route and declares its JSON shape.
- **Uvicorn** binds a socket and speaks HTTP. It forwards requests to the application through ASGI, the interface between the server and the Python app.
- **Pydantic** uses annotations to validate inputs and describe schemas. `project_id: UUID` rejects malformed identifiers before the function runs. A response model controls documented types. Files, symbols, and evidence returned by the API are metadata from existing engines.
- **Dependency injection** means FastAPI supplies a route argument. `Registry = Annotated[ProjectRegistry, Depends(registry_for)]` gets that application's registry from server state. Tests create a separate app with its own registry.
- **Services** call the existing engines. `analyze_project()` supplies analysis budgets, builds a symbol index, and publishes the snapshot. Graph services reuse the stored analysis.
- **Middleware** receives the request before routing. It checks the loopback peer and Host, blocks cross-origin requests, bounds POST bodies, adds an ID, and logs only method, status, duration and request ID.
- A **synchronous** route uses `def` and runs in FastAPI's thread pool. Filesystem and AST work can block that worker without blocking the event loop. **Asynchronous** middleware uses `async def` and awaits I/O. A semaphore limits concurrent engine operations. Async alone does not prevent CPU saturation.

```mermaid
flowchart LR
    Request["Local HTTP client"] --> Uvicorn
    Uvicorn --> Guard["Local request and size checks"]
    Guard --> Route["Validated FastAPI route"]
    Route --> Service["Scanner, analysis or graph service"]
    Service --> Store["Per-project snapshot registry"]
    Store --> Response["Pydantic JSON with X-Request-ID"]
```

## Snapshots, limits and local safety

Configure approved roots using `NEXUS_WORKSPACE_ROOTS`. Separate multiple roots with semicolons in Windows PowerShell. The request's `workspace` number selects an entry in that list. Without configuration, the server starts and reports zero available workspaces. Clients send relative paths and cannot add workspace roots.

POST scan replaces the scan and invalidates analysis and graphs. POST analyze replaces analysis and invalidates graphs. A failed refresh that was admitted leaves the affected snapshots unavailable. POST graph reuses the requested projection while its source analysis remains valid. Responses give a capture time and revision. A graph also reports the analysis time and revision. The server does not watch the filesystem. Request a refresh after edits.

Defaults allow four registered projects, one expensive operation at a time, 1,000 files and 5,000 visited entries per inventory, a 256 MiB combined file-size ceiling, 512 KiB per text read and 256 KiB per Python source. Further limits cover AST nodes, retained analysis records, graph sizes, JSON body bytes, and traversal depth. The default collection page is 50, with a maximum of 200 and a graph maximum of 50. Positive integer environment settings such as `NEXUS_MAX_FILES`, `NEXUS_MAX_PAGE_SIZE`, `NEXUS_MAX_GRAPH_PAGE_SIZE` and `NEXUS_MAX_DEPTH` override corresponding configuration values at startup.

Run on loopback with one worker. The registry and operation limits are per process. Local processes on the same machine can access this unauthenticated API. Approve only trusted checkouts. Canonical path and link checks protect normal local use, but the engine does not sandbox against hostile code that can modify the filesystem concurrently or against malicious parser inputs. Keep the default link and directory exclusions. Never expose the server publicly in this phase.

## Test and debug

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
python -S .github/scripts/verify_cli.py
```

`tests/api/test_api.py` uses FastAPI's TestClient and temporary directories. Start with one failing endpoint and check the structured response code and request ID. Confirm the required predecessor operation succeeded. Inspect the schema and then follow the route to its service and engine. [Endpoint reference](API_REFERENCE.md) · [Exercises](FASTAPI_EXERCISES.md)
