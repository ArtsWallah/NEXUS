"""Health and local project registration routes."""
from uuid import UUID

from fastapi import APIRouter, Response

from ... import __version__
from ..dependencies import Page, Registry, paginate
from ..schemas import Collection, Health, ProjectCreate, ProjectView, Version

router = APIRouter()


@router.get("/health", tags=["Server"], response_model=Health, responses={
    200: {"content": {"application/json": {"example": {"status": "ok", "workspaces_configured": 1}}}},
})
def health(registry: Registry):
    """Check whether the server responds and how many workspaces are configured."""
    return Health(workspaces_configured=len(registry.workspaces))


@router.get("/version", tags=["Server"], response_model=Version)
def version():
    """Report the running API and NEXUS package versions."""
    return Version(nexus_version=__version__)


@router.post("/projects", tags=["Projects"], status_code=201, response_model=ProjectView)
def register_project(payload: ProjectCreate, registry: Registry):
    """Register a directory relative to a configured local workspace."""
    return registry.register(payload)


@router.get("/projects", tags=["Projects"], response_model=Collection[ProjectView])
def list_projects(registry: Registry, page: Page):
    """List registrations in creation order. No absolute paths are returned."""
    return paginate(registry.list(), page.bounds(registry))


@router.get("/projects/{project_id}", tags=["Projects"], response_model=ProjectView)
def get_project(project_id: UUID, registry: Registry):
    """Read registration metadata by UUID."""
    return registry.get(project_id)


@router.delete("/projects/{project_id}", tags=["Projects"], status_code=204, response_class=Response)
def remove_project(project_id: UUID, registry: Registry):
    """Remove the in-memory registration and its snapshots."""
    registry.remove(project_id)
    return Response(status_code=204)
