"""Thread-safe temporary registrations and bounded result snapshots."""
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from threading import BoundedSemaphore, RLock
from typing import Generic, TypeVar
from uuid import UUID, uuid4

from ..utils.helpers import is_link
from .config import Settings
from .exceptions import ApiFailure, rejected_path
from .schemas import ProjectCreate, ProjectView, SnapshotInfo

T = TypeVar("T")


def _checked_directory(path: Path) -> Path:
    """Reject links or reparse points anywhere in the selected directory chain."""
    try:
        if not path.is_absolute() or path.anchor.startswith(("\\\\", "//")):
            raise rejected_path()
        for part in reversed((path, *path.parents)):
            info = part.lstat()
            if is_link(info) or not stat.S_ISDIR(info.st_mode):
                raise rejected_path()
        return path.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        raise rejected_path() from None


@dataclass(frozen=True, slots=True)
class Snapshot(Generic[T]):
    info: SnapshotInfo
    value: T


@dataclass(slots=True)
class Project:
    view: ProjectView
    root: Path
    identity: tuple[int, int]
    busy: bool = False
    revision: int = 0
    results: dict[str, Snapshot[object]] = field(default_factory=dict)


class ProjectRegistry:
    """Keep one scan and analysis plus a small fixed set of graph projections per project."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        try:
            self.workspaces = tuple(_checked_directory(root) for root in settings.workspace_roots)
        except ApiFailure:
            raise ValueError("Configured workspace roots must be absolute local directories without links.") from None
        self._projects: dict[UUID, Project] = {}
        self._guard = RLock()
        self._slots = BoundedSemaphore(settings.max_operations)

    def _resolve(self, workspace: int, relative: str) -> tuple[Path, tuple[int, int]]:
        if workspace >= len(self.workspaces):
            raise ApiFailure(400, "workspace_not_configured",
                             "Configure an allowed workspace and select its index.")
        approved = _checked_directory(self.workspaces[workspace])
        if approved != self.workspaces[workspace]:
            raise rejected_path()
        candidate = _checked_directory(approved.joinpath(*relative.split("/")))
        if not candidate.is_relative_to(approved):
            raise rejected_path()
        try:
            info = candidate.lstat()
        except OSError:
            raise rejected_path() from None
        if is_link(info) or not stat.S_ISDIR(info.st_mode):
            raise rejected_path()
        return candidate, (info.st_dev, info.st_ino)

    def revalidate(self, project: Project) -> Path:
        root, identity = self._resolve(project.view.workspace, project.view.path)
        if (root, identity) != (project.root, project.identity):
            raise rejected_path()
        return root

    def register(self, request: ProjectCreate) -> ProjectView:
        root, identity = self._resolve(request.workspace, request.path)
        with self._guard:
            if any(project.root == root or (identity[1] != 0 and project.identity == identity)
                   for project in self._projects.values()):
                raise ApiFailure(409, "project_exists", "This directory is already registered.")
            if len(self._projects) >= self.settings.max_projects:
                raise ApiFailure(429, "project_capacity", "Unregister a project before adding another.")
            view = ProjectView(id=uuid4(), name=request.name, path=request.path,
                               workspace=request.workspace, registered_at=datetime.now(timezone.utc),
                               last_analysis_at=None)
            self._projects[view.id] = Project(view, root, identity)
            return view

    def _get(self, project_id: UUID) -> Project:
        project = self._projects.get(project_id)
        if project is None:
            raise ApiFailure(404, "project_not_found", "The project is not registered.")
        return project

    def get(self, project_id: UUID) -> ProjectView:
        with self._guard:
            return self._get(project_id).view

    def list(self) -> list[ProjectView]:
        with self._guard:
            return [project.view for project in self._projects.values()]

    def remove(self, project_id: UUID) -> None:
        with self._guard:
            project = self._get(project_id)
            if project.busy:
                raise ApiFailure(409, "project_busy", "Wait for the project's current operation.")
            del self._projects[project_id]

    @contextmanager
    def capacity(self) -> Iterator[None]:
        if not self._slots.acquire(blocking=False):
            raise ApiFailure(429, "operation_capacity", "The server is busy. Try again shortly.")
        try:
            yield
        finally:
            self._slots.release()

    @contextmanager
    def operation(self, project_id: UUID) -> Iterator[Project]:
        with self._guard:
            project = self._get(project_id)
            if project.busy:
                raise ApiFailure(409, "project_busy", "Wait for the project's current operation.")
            project.busy = True
        try:
            with self.capacity():
                self.revalidate(project)
                yield project
        finally:
            with self._guard:
                project.busy = False

    def clear(self, project: Project, *, scan: bool = False) -> None:
        with self._guard:
            for key in tuple(project.results):
                if scan or key != "scan":
                    del project.results[key]

    def read(self, project_id: UUID, key: str) -> Snapshot[object]:
        with self._guard:
            project = self._get(project_id)
            result = project.results.get(key)
        self.revalidate(project)
        if result is None:
            prerequisite = "build the graph" if key.startswith("graph:") else f"run {key}"
            raise ApiFailure(409, "missing_snapshot", f"First {prerequisite} for this project.")
        return result

    def current(self, project: Project, key: str) -> Snapshot[object] | None:
        with self._guard:
            return project.results.get(key)

    def publish(
        self, project: Project, key: str, value: T, *, analysis: SnapshotInfo | None = None,
    ) -> Snapshot[T]:
        self.revalidate(project)
        with self._guard:
            project.revision += 1
            captured = datetime.now(timezone.utc)
            snapshot = Snapshot(
                SnapshotInfo(revision=project.revision, captured_at=captured,
                             analysis_revision=analysis.revision if analysis else None,
                             analysis_captured_at=analysis.captured_at if analysis else None),
                value,
            )
            project.results[key] = snapshot
            if key == "analysis":
                project.view = project.view.model_copy(update={"last_analysis_at": captured})
            return snapshot
