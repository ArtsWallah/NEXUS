# Practice with NEXUS and FastAPI

Start the localhost server using the bundled examples workspace. Use a temporary checkout while experimenting with code.

## Beginner

1. Request the health route from PowerShell. **Hint:** use `Invoke-RestMethod`.
2. Find the package version in Swagger. **Hint:** find the Server group.
3. Register the shop fixture. **Hint:** send its relative path and workspace index 0.
4. Request the scan summary before scanning. **Hint:** compare it with the same GET after the POST.
5. Ask for two files. **Hint:** inspect the page metadata and the request ID.

## Intermediate

6. Find `PaymentLogger.emit`. **Hint:** search the qualified name after analysis.
7. List only medium-severity findings. **Hint:** use the severity query parameter.
8. Construct call and dependency projections. **Hint:** they share one analysis revision.
9. Limit the database impact query to one hop. **Hint:** compare its count with the unrestricted example.
10. Compare forward and reverse paths. **Hint:** reverse mode swaps the direction of traversal.

## Advanced

11. Configure a lower file ceiling in a scratch server. **Hint:** restart with `NEXUS_MAX_FILES` set.
12. Write a test for registration removal. **Hint:** use TestClient and assert that the directory still exists.
13. Explain why running analysis twice invalidates the graph. **Hint:** compare the analysis revision fields.
14. Demonstrate the 429 operation ceiling without increasing worker count. **Hint:** use a test event to hold one scan while requesting another project.
15. Compare the work done by route, service, registry and graph engine for a shortest-path request. **Hint:** begin in `routes/graph.py` and follow the path toward the stored graph.

## Solutions

1. `Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health'` reports status and root count.
2. Open `/docs`, expand GET `/api/v1/version`, and use Try it out. The response contains `api_version` and `nexus_version`.
3. POST `@{name='Shop';path='graph_sample';workspace=0} | ConvertTo-Json` to `/projects` with the JSON content type.
4. The first GET returns 409. After `POST /scan`, the same GET reports the inventory and its revision.
5. Request `/files?offset=0&limit=2`. The body contains two items and a next offset when more files exist. Use `Invoke-WebRequest` instead of `Invoke-RestMethod` to inspect response headers directly.
6. Request `/symbols/search?name=PaymentLogger.emit&qualified=true&type=method`. The name matches the class-qualified method exactly.
7. Request `/quality?severity=MEDIUM`. Any returned items carry that severity.
8. POST `{"type":"calls"}` and `{"type":"dependencies"}` to `/graph`. Both capture the same source analysis revision.
9. Query `/graph/impact?file=shop%2Fdatabase.py&depth=1`. Payment and users are the only observed dependents at one hop.
10. Use `source=shop%2Fdatabase.py&target=main.py&reverse=true` to traverse the same links from the other end.
11. Set `$env:NEXUS_MAX_FILES = '2'` before starting the server. Register and scan the shop fixture, then verify the 413 error.
12. The existing `test_project_registration_listing_duplicate_and_removal` shows creation, removal, the missing registration response, and a surviving source file.
13. A new analysis allocates a new revision and clears old graph snapshots. Build a graph again to capture the new source revision.
14. The concurrency test uses a mocked scanner with two threading events. One request occupies the permit. The other returns 429 while health still responds.
15. The route validates selectors and depth. The registry provides the snapshot. The graph resolver maps file paths to IDs, and Phase 3 BFS returns distance, path and evidence. Pydantic serializes the bounded response.

## Interview practice

- **Why return 409 for a missing graph snapshot?** The project exists, but its current operation sequence lacks a prerequisite.
- **What does a synchronous FastAPI route do while reading files?** It occupies a worker thread while the asynchronous event loop can keep handling requests.
- **How does a UUID differ from authorization?** A UUID identifies a resource. It does not grant permission or authenticate a caller.
- **Why bound edge evidence separately from page size?** A single logical edge can have many source observations, so page size alone cannot bound its nested payload.
- **How can a client correlate an error with a log?** Use the `X-Request-ID` response header or the error body's `request_id` value.
