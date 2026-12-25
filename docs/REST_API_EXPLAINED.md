# REST APIs from the beginning

A **client** sends a request. A **server** receives it and replies. Your PowerShell session, a browser, or a test can be a client. Uvicorn runs NEXUS as a server. A **frontend** displays controls to a person. A **backend** accepts operations and does the work. Swagger is a tool for exploring NEXUS's backend.

## Address a server

An IP address identifies a network interface. **Localhost** names the loopback interface on your computer. The IPv4 loopback address is `127.0.0.1`. A **port** identifies a network service on that address. The NEXUS walkthrough uses port `8000`.

`http://127.0.0.1:8000/api/v1/health` consists of the HTTP scheme, loopback host, port, and endpoint path. **HTTP** defines the request and response exchange. **HTTPS** adds transport encryption and server identity validation. This local development API uses HTTP on loopback.

```mermaid
sequenceDiagram
    participant Client as PowerShell
    participant Server as NEXUS on 127.0.0.1
    Client->>Server: GET /api/v1/health
    Server-->>Client: 200 with JSON body
```

## Choose a verb

| Verb | Usual purpose | NEXUS example |
| --- | --- | --- |
| GET | Read a resource | Read the languages in the last scan |
| POST | Create a resource or request work | Register a project or refresh its scan |
| PUT | Replace a resource | This API has no PUT routes |
| PATCH | Update selected fields | This API has no PATCH routes |
| DELETE | Remove a resource | Remove a project registration and its snapshots |

REST organizes routes around resources such as projects and analysis snapshots. A **path parameter** identifies a specific resource. In `/projects/{project_id}/files`, replace `{project_id}` with the UUID returned at registration. A **query parameter** changes a view of the resource. For example, `?offset=0&limit=5` requests the first page of five files.

## Read a request and response

A **request body** can contain a JSON object. JSON represents objects, arrays, strings, numbers, booleans, and null. A **header** supplies metadata about the exchange. `Content-Type: application/json` tells the server how to read the request body. The response's `X-Request-ID` correlates the reply with a server log entry.

```powershell
$api = 'http://127.0.0.1:8000/api/v1'
$body = @{ name = 'Shop'; path = 'graph_sample'; workspace = 0 } | ConvertTo-Json
$project = Invoke-RestMethod -Method Post -Uri "$api/projects" -ContentType 'application/json' -Body $body
$project.id
```

The **response body** can contain the result or a structured error. An HTTP status code describes the outcome before you interpret the body.

| Status | Meaning in NEXUS |
| --- | --- |
| 200 / 201 / 204 | Successful operation, registration created, or registration removed with an empty body |
| 400 | Invalid local operation, workspace selection, host or origin |
| 404 | Project or unambiguous module path unavailable |
| 409 | Duplicate registration, missing snapshot or operation conflict |
| 413 | Request, inventory, analysis or graph limit exceeded |
| 422 | Body, path parameter or query validation failed |
| 429 | Server capacity exhausted |
| 500 | Unexpected server failure, with a request ID for diagnosis |

Try `Invoke-RestMethod "$api/health"`. Then call the scan summary before scanning a registered project and observe the 409 response. [Complete workflow](PHASE_4A_GUIDE.md)
