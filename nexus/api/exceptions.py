"""Translate internal failures into public, request-correlated errors."""
import logging
from http import HTTPStatus
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from ..core.discovery import RepositoryLimitError
from ..graph.directed_graph import GraphLimitError
from .schemas import ApiErrorView, ErrorDetail

LOGGER = logging.getLogger("uvicorn.error.nexus")


class ApiFailure(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def rejected_path() -> ApiFailure:
    return ApiFailure(400, "invalid_project_directory",
                      "Select a real directory under the approved workspace, without links.")


def error_response(
    request_id: str, status: int, code: str, message: str, *,
    details: list[ErrorDetail] | None = None, headers: dict[str, str] | None = None,
) -> JSONResponse:
    error = ApiErrorView(code=code, message=message, request_id=request_id, details=details or [])
    return JSONResponse(
        error.model_dump(mode="json"), status_code=status,
        headers={**(headers or {}), "X-Request-ID": request_id, "Cache-Control": "no-store"},
    )


def install_handlers(app: FastAPI) -> None:
    def identifier(request: Request) -> str:
        return getattr(request.state, "request_id", None) or uuid4().hex

    @app.exception_handler(ApiFailure)
    async def api_failure(request: Request, error: ApiFailure):
        return error_response(identifier(request), error.status, error.code, error.message)

    @app.exception_handler(RepositoryLimitError)
    async def budget_failure(request: Request, error: RepositoryLimitError):
        return error_response(identifier(request), 413, "repository_limit",
                              "The repository exceeds a configured processing limit.")

    @app.exception_handler(GraphLimitError)
    async def graph_budget_failure(request: Request, error: GraphLimitError):
        return error_response(identifier(request), 413, "graph_limit",
                              "The graph exceeds a configured node or edge limit.")

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError):
        details = []
        for item in error.errors()[:10]:
            loc = item["loc"]
            safe = loc[:1] if item["type"] in {"extra_forbidden", "json_invalid"} else loc
            details.append(ErrorDetail(location=".".join(map(str, safe)), reason=item["type"]))
        return error_response(identifier(request), 422, "validation_error",
                              "Check the request body, identifier or query parameters.", details=details)

    @app.exception_handler(HTTPException)
    async def http_failure(request: Request, error: HTTPException):
        status = error.status_code
        if status >= 500:
            return error_response(identifier(request), 500, "internal_error",
                                  "The server could not complete the request.")
        message = {404: "Resource not found.", 405: "Method not allowed."}.get(status)
        try:
            message = message or HTTPStatus(status).phrase
        except ValueError:
            message = "Request failed."
        return error_response(identifier(request), status, "http_error", message, headers=error.headers)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception):
        request_id = identifier(request)
        LOGGER.error("Unhandled error request_id=%s kind=%s", request_id, type(error).__name__)
        return error_response(request_id, 500, "internal_error",
                              "The server could not complete the request.")
