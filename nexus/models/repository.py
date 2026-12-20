"""Metadata records passed between scanning and reporting."""
from dataclasses import dataclass


@dataclass(slots=True)
class FileMetadata:
    name: str
    path: str
    extension: str
    language: str
    category: str
    size: int
    modified_at: str
    is_empty: bool
    is_binary: bool | None = None
    status: str = "pending"
    physical_lines: int | None = None
    blank_lines: int | None = None
    nonblank_lines: int | None = None


@dataclass(slots=True)
class LanguageStats:
    language: str
    category: str
    file_count: int = 0
    nonblank_lines: int | None = None
    size: int = 0
    percentage: float = 0.0
    analyzed_files: int = 0


@dataclass(slots=True)
class DuplicateGroup:
    sha256: str
    size: int
    paths: list[str]
    redundant_copies: int
    recoverable_bytes: int


@dataclass(slots=True)
class ScanWarning:
    path: str
    code: str
    message: str


@dataclass(slots=True)
class RepositoryStats:
    total_files: int
    total_subdirectories: int
    total_size: int
    analyzed_files: int
    physical_lines: int | None
    blank_lines: int | None
    nonblank_lines: int | None
    programming_languages: int
    primary_programming_language: str | None
    languages: list[LanguageStats]
    largest_files: list[str]
    empty_files: list[str]
    skipped_files: list[str]


@dataclass(slots=True)
class ScanResult:
    repository_name: str
    scanned_at: str
    duration_seconds: float
    stats: RepositoryStats
    files: list[FileMetadata]
    directories: list[str]
    warnings: list[ScanWarning]
    duplicate_groups: list[DuplicateGroup] | None
    redundant_copies: int | None
    recoverable_bytes: int | None
