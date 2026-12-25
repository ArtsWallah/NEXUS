"""Repository inventory endpoints."""
from typing import cast
from uuid import UUID

from fastapi import APIRouter

from ...models.repository import FileMetadata, LanguageStats, ScanResult
from ..dependencies import Page, Registry, paginate
from ..registry import Snapshot
from ..schemas import Collection, ScanOptions, ScanSummary, SnapshotView
from ..services import scan_project

router = APIRouter(prefix="/projects/{project_id}", tags=["Repository intelligence"])


def _summary(result: Snapshot[ScanResult]) -> SnapshotView[ScanSummary]:
    stats = result.value.stats
    data = ScanSummary(
        total_files=stats.total_files, total_subdirectories=stats.total_subdirectories,
        total_bytes=stats.total_size, analyzed_files=stats.analyzed_files,
        physical_lines=stats.physical_lines, blank_lines=stats.blank_lines,
        nonblank_lines=stats.nonblank_lines, primary_language=stats.primary_programming_language,
        empty_files=len(stats.empty_files), skipped_files=len(stats.skipped_files),
        redundant_copies=result.value.redundant_copies, warnings=len(result.value.warnings),
        duration_seconds=result.value.duration_seconds,
    )
    return SnapshotView(snapshot=result.info, data=data)


@router.post("/scan", response_model=SnapshotView[ScanSummary])
def refresh_scan(project_id: UUID, registry: Registry, payload: ScanOptions | None = None):
    """Scan the approved repository and invalidate earlier scan, analysis and graph snapshots."""
    return _summary(scan_project(registry, project_id, payload or ScanOptions()))


@router.get("/scan/summary", response_model=SnapshotView[ScanSummary])
def scan_summary(project_id: UUID, registry: Registry):
    """Read the last successful scan summary."""
    return _summary(cast(Snapshot[ScanResult], registry.read(project_id, "scan")))


@router.get("/files", response_model=SnapshotView[Collection[FileMetadata]])
def scan_files(project_id: UUID, registry: Registry, page: Page):
    """List scanned file metadata without opening or returning source."""
    result = cast(Snapshot[ScanResult], registry.read(project_id, "scan"))
    return SnapshotView(snapshot=result.info, data=paginate(result.value.files, page.bounds(registry)))


@router.get("/languages", response_model=SnapshotView[Collection[LanguageStats]])
def scan_languages(project_id: UUID, registry: Registry, page: Page):
    """Read file counts and language percentages from the scan snapshot."""
    result = cast(Snapshot[ScanResult], registry.read(project_id, "scan"))
    return SnapshotView(snapshot=result.info, data=paginate(result.value.stats.languages, page.bounds(registry)))
