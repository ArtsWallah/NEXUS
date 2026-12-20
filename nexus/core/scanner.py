"""Traverse a repository and aggregate its metadata."""
import heapq
import os
import stat
from collections.abc import Iterable
from pathlib import Path
from time import perf_counter

from ..models.repository import (
    FileMetadata, LanguageStats, RepositoryStats, ScanResult, ScanWarning,
)
from ..utils.constants import DEFAULT_EXCLUSIONS, TEXT_LIMIT
from ..utils.helpers import expand_user_path, is_link, utc_timestamp
from .duplicate_detector import DuplicateDetector
from .file_analyzer import FileAnalyzer


def _statistics(files: list[FileMetadata], directory_count: int) -> RepositoryStats:
    by_language: dict[str, LanguageStats] = {}
    total_size = analyzed = physical = nonblank = 0
    empty_files: list[str] = []
    skipped_files: list[str] = []
    for item in files:
        if item.language not in by_language:
            by_language[item.language] = LanguageStats(item.language, item.category)
        group = by_language[item.language]
        group.file_count += 1
        group.size += item.size
        total_size += item.size
        if item.is_empty:
            empty_files.append(item.path)
        if item.physical_lines is not None and item.nonblank_lines is not None:
            analyzed += 1
            physical += item.physical_lines
            nonblank += item.nonblank_lines
            group.analyzed_files += 1
            group.nonblank_lines = (group.nonblank_lines or 0) + item.nonblank_lines
        else:
            skipped_files.append(item.path)

    languages = sorted(
        by_language.values(), key=lambda group: (-group.file_count, group.language),
    )
    for group in languages:
        group.percentage = 100 * group.file_count / len(files)
    programming = [group.language for group in languages if group.category == "programming"]
    largest = heapq.nsmallest(10, files, key=lambda item: (-item.size, item.path))
    return RepositoryStats(
        total_files=len(files),
        total_subdirectories=directory_count,
        total_size=total_size,
        analyzed_files=analyzed,
        physical_lines=physical if analyzed else None,
        blank_lines=physical - nonblank if analyzed else None,
        nonblank_lines=nonblank if analyzed else None,
        programming_languages=len(programming),
        primary_programming_language=programming[0] if programming else None,
        languages=languages,
        largest_files=[item.path for item in largest],
        empty_files=empty_files,
        skipped_files=skipped_files,
    )


class RepositoryScanner:
    """Scan local directories without executing repository code."""

    def __init__(
        self, exclusions: Iterable[str] = (), max_text_bytes: int = TEXT_LIMIT,
    ) -> None:
        self.exclusions = DEFAULT_EXCLUSIONS.union(name.casefold() for name in exclusions)
        self.analyzer = FileAnalyzer(max_text_bytes)

    def scan(
        self, directory: str | Path, *, duplicates: bool = False,
        excluded_file: str | Path | None = None,
    ) -> ScanResult:
        """Return scan metadata. Invalid roots raise a filesystem or value error."""
        started = perf_counter()
        scanned_at = utc_timestamp()
        requested = expand_user_path(Path(directory))
        info = requested.lstat()
        if is_link(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError("The scan path must be a directory that is not a link.")
        try:
            root = requested.resolve(strict=True)
            omitted = (
                expand_user_path(Path(excluded_file)).resolve()
                if excluded_file is not None else None
            )
        except RuntimeError as error:
            # Python 3.10 pathlib uses RuntimeError for resolution loops.
            raise ValueError(f"Could not resolve scan or output path: {error}") from error
        files: list[FileMetadata] = []
        directories: list[str] = []
        warnings: list[ScanWarning] = []
        pending = [(root, "")]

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
                        relative = (
                            f"{directory_path}/{entry.name}" if directory_path else entry.name
                        )
                        try:
                            info = entry.stat(follow_symlinks=False)
                            if is_link(info):
                                warnings.append(ScanWarning(relative, "link", "Skipped link or reparse point."))
                            elif stat.S_ISDIR(info.st_mode):
                                if entry.name.casefold() not in self.exclusions:
                                    directories.append(relative)
                                    pending.append((Path(entry.path), relative))
                            elif stat.S_ISREG(info.st_mode):
                                path = Path(entry.path)
                                if path == omitted:
                                    continue
                                item, warning = self.analyzer.analyze(path, relative, info)
                                files.append(item)
                                if warning:
                                    warnings.append(warning)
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

        files.sort(key=lambda item: item.path)
        directories.sort()
        groups = DuplicateDetector().detect(root, files, warnings) if duplicates else None
        stats = _statistics(files, len(directories))
        return ScanResult(
            root.name or root.anchor, scanned_at, perf_counter() - started,
            stats, files, directories, sorted(warnings, key=lambda warning: (warning.path, warning.code)),
            groups,
            sum(group.redundant_copies for group in groups) if groups is not None else None,
            sum(group.recoverable_bytes for group in groups) if groups is not None else None,
        )
