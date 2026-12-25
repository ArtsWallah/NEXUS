"""FastAPI application factory for one trusted local operator."""
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .. import __version__
from .config import Settings
from .exceptions import install_handlers
from .middleware import LocalRequests
from .registry import ProjectRegistry
from .routes import analysis, graph, projects, scan
from .schemas import ApiErrorView


class _SuppressAccessTargets(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return False


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Uvicorn's access logger would include the raw query string.
    access = logging.getLogger("uvicorn.access")
    filter_ = _SuppressAccessTargets()
    access.addFilter(filter_)
    try:
        yield
    finally:
        access.removeFilter(filter_)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build an isolated registry and API from server-owned configuration."""
    if settings is None:
        settings = Settings.from_environment()
    app = FastAPI(
        title="NEXUS Local Repository API",
        version=__version__,
        description=(
            "Local repository intelligence, Python analysis, and static graphs. "
            "Register an approved project, run scan or analysis, then build a graph. "
            "Read endpoints return timestamped snapshots. Bind this unauthenticated API to loopback."
        ),
        lifespan=lifespan,
        openapi_tags=[
            {"name": "Server", "description": "Health and version."},
            {"name": "Projects", "description": "Temporary workspace registrations."},
            {"name": "Repository intelligence", "description": "File and language inventories."},
            {"name": "Code intelligence", "description": "Static Python source analysis."},
            {"name": "Knowledge graph", "description": "Cached projections and module traversals."},
        ],
        responses={
            400: {"model": ApiErrorView, "description": "Invalid local operation."},
            404: {"model": ApiErrorView, "description": "Project or graph module not found."},
            409: {"model": ApiErrorView, "description": "Conflict or missing prerequisite snapshot."},
            413: {"model": ApiErrorView, "description": "A configured resource limit was exceeded."},
            422: {"model": ApiErrorView, "description": "Request validation failed.", "content": {
                "application/json": {"example": {
                    "code": "validation_error", "message": "Check the request body, identifier or query parameters.",
                    "request_id": "example-request-id",
                    "details": [{"location": "path.project_id", "reason": "uuid_parsing"}],
                }},
            }},
            429: {"model": ApiErrorView, "description": "Local operation or registration capacity exceeded."},
            500: {"model": ApiErrorView, "description": "Unexpected failure with a request identifier."},
        },
    )
    app.state.registry = ProjectRegistry(settings)
    install_handlers(app)
    app.add_middleware(LocalRequests, max_body_bytes=settings.max_body_bytes)
    for router in (projects.router, scan.router, analysis.router, graph.router):
        app.include_router(router, prefix="/api/v1")
    return app


app = create_app()
