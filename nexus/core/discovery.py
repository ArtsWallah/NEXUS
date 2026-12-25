"""Shared repository discovery for scan and analysis."""
import os
import stat
from collections.abc import Iterator, Set
from dataclasses import dataclass
from pathlib import Path

from ..models.repository import ScanWarning
from ..utils.helpers import expand_user_path, is_link


class RepositoryLimitError(ValueError):
    """Repository processing exceeded a caller-supplied budget."""


class RepositoryPathError(ValueError):
    """A requested repository root is not suitable for discovery."""


@dataclass(frozen=True, slots=True)
class InventoryBudget:
    max_entries: int
    max_files: int
    max_bytes: int


def resolve_repository(
    directory: str | Path, excluded_file: str | Path | None, *,
    expected_root: Path | None = None,
) -> tuple[Path, Path | None]:
    """Validate the scan root and normalize the optional report destination."""
    requested = expand_user_path(Path(directory))
    info = requested.lstat()
    if is_link(info) or not stat.S_ISDIR(info.st_mode):
        raise RepositoryPathError("The scan path must be a directory that is not a link.")
    try:
        root = requested.resolve(strict=True)
        omitted = (
            expand_user_path(Path(excluded_file)).resolve()
            if excluded_file is not None else None
        )
    except RuntimeError as error:
        # Python 3.10 pathlib uses RuntimeError for resolution loops.
        raise RepositoryPathError(f"Could not resolve scan or output path: {error}") from error
    if expected_root is not None and root != expected_root:
        raise RepositoryPathError("The resolved directory differs from its approved path.")
    return root, omitted


def walk_repository(
    root: Path, omitted: Path | None, exclusions: Set[str], warnings: list[ScanWarning],
    *, budget: InventoryBudget | None = None,
) -> Iterator[tuple[Path, str, os.stat_result]]:
    """Yield each included regular file or directory with observed metadata."""
    pending = [(root, "")]
    entries_seen = files_seen = file_bytes = 0

    while pending:
        current, directory_path = pending.pop()
        try:
            if current != root and is_link(current.lstat()):
                warnings.append(ScanWarning(
                    directory_path, "link", "Directory became a link.",
                ))
                continue
            with os.scandir(current) as entries:
                for entry in entries:
                    if budget is not None:
                        entries_seen += 1
                        if entries_seen > budget.max_entries:
                            raise RepositoryLimitError("Repository entry limit exceeded.")
                    relative = (
                        f"{directory_path}/{entry.name}" if directory_path else entry.name
                    )
                    try:
                        info = entry.stat(follow_symlinks=False)
                        if is_link(info):
                            warnings.append(ScanWarning(relative, "link", "Skipped link or reparse point."))
                        elif stat.S_ISDIR(info.st_mode):
                            if entry.name.casefold() not in exclusions:
                                path = Path(entry.path)
                                pending.append((path, relative))
                                yield path, relative, info
                        elif stat.S_ISREG(info.st_mode):
                            path = Path(entry.path)
                            if path == omitted:
                                continue
                            if budget is not None:
                                files_seen += 1
                                file_bytes += info.st_size
                                if files_seen > budget.max_files:
                                    raise RepositoryLimitError("Repository file count limit exceeded.")
                                if file_bytes > budget.max_bytes:
                                    raise RepositoryLimitError("Repository size limit exceeded.")
                            yield path, relative, info
                        else:
                            warnings.append(ScanWarning(relative, "special_file", "Skipped special file."))
                    except OSError:
                        warnings.append(ScanWarning(relative, "entry_error", "Could not inspect entry."))
        except OSError:
            if current == root:
                raise
            warnings.append(ScanWarning(
                directory_path, "directory_error", "Could not read directory.",
            ))
