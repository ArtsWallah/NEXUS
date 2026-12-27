"""Render scan metadata as JSON or a terminal dashboard."""
import json
import os
import stat
import tempfile
from collections.abc import Callable, Iterable, Iterator
from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import TextIO

from ..models.repository import ScanResult
from ..utils.constants import SCHEMA_VERSION
from ..utils.helpers import expand_user_path, format_size, is_link


def write_json(
    stream: TextIO, result: ScanResult, tree: Iterable[str] | None = None,
) -> None:
    """Write the Phase 1 schema."""
    write_json_document(stream, result, SCHEMA_VERSION, tree=tree)


def write_json_document(
    stream: TextIO, result: object, version: int, *, report_kind: str | None = None,
    tree: Iterable[str] | None = None,
) -> None:
    """Stream JSON without copying all the dataclasses into dictionaries."""
    def record(value: object) -> dict[str, object]:
        if isinstance(value, type) or not is_dataclass(value):
            raise TypeError(f"Cannot encode {type(value).__name__}")
        return {
            field.name: getattr(value, field.name)
            for field in fields(value) if field.metadata.get("report", True)
        }

    payload: dict[str, object] = {"schema_version": version}
    if report_kind is not None:
        payload["report_kind"] = report_kind
    payload.update(record(result))
    encoder = json.JSONEncoder(default=record, ensure_ascii=True)
    stream.write("{\n")
    for index, (key, value) in enumerate(payload.items()):
        if index:
            stream.write(",\n")
        stream.write(f"  {encoder.encode(key)}: ")
        for chunk in encoder.iterencode(value):
            stream.write(chunk)
    if tree is not None:
        stream.write(',\n  "tree": [')
        for index, line in enumerate(tree):
            if index:
                stream.write(",")
            stream.write("\n    " + encoder.encode(line))
        stream.write("\n  ]")
    stream.write("\n}\n")


def validate_output(path: Path, *, overwrite: bool) -> None:
    """Reject invalid report destinations before scanning or writing."""
    if not stat.S_ISDIR(path.parent.stat().st_mode):
        raise NotADirectoryError(f"Output parent is not a directory: {path.parent}")
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if is_link(info) or not stat.S_ISREG(info.st_mode):
        raise ValueError(f"Output destination must be a regular file: {path}")
    if not overwrite:
        raise FileExistsError("Output already exists. Pass --overwrite to replace it.")


def save_json(
    path: Path, result: ScanResult, tree: Iterable[str] | None = None,
    *, overwrite: bool = False,
) -> None:
    """Save a Phase 1 report."""
    save_report(path, lambda stream: write_json(stream, result, tree), overwrite=overwrite)


def save_report(
    path: Path, write: Callable[[TextIO], None], *, overwrite: bool = False,
) -> None:
    """Preserve existing reports unless overwrite was requested."""
    path = expand_user_path(path)
    validate_output(path, overwrite=overwrite)
    if not overwrite:
        stream = path.open("x", encoding="utf-8", newline="\n")
        try:
            with stream:
                write(stream)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return

    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=path.parent,
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            write(stream)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def dashboard(result: ScanResult) -> Iterator[str]:
    """Yield terminal dashboard sections and their rows."""
    stats = result.stats
    yield f"NEXUS | {result.repository_name}"
    yield f"Scanned {result.scanned_at} in {result.duration_seconds:.3f} s"
    yield (
        f"{stats.total_files} files | {stats.total_subdirectories} subdirectories | "
        f"{format_size(stats.total_size)}"
    )
    yield f"Line counts available for {stats.analyzed_files}/{stats.total_files} files"
    if stats.physical_lines is None:
        yield "Line totals unavailable"
    else:
        yield (f"{stats.physical_lines} physical lines | {stats.blank_lines} blank | "
               f"{stats.nonblank_lines} nonblank")
    yield (f"Programming languages: {stats.programming_languages} | "
           f"Primary: {stats.primary_programming_language or 'None'}")
    if stats.languages:
        yield "\nLanguage distribution (% of all scanned files)"
        for group in stats.languages:
            line_count = group.nonblank_lines
            nonblank = "unavailable" if line_count is None else str(line_count)
            label = "file" if group.file_count == 1 else "files"
            yield (
                f"  {group.language}: {group.file_count} {label} "
                f"({group.percentage:.1f}%), {nonblank} nonblank lines, "
                f"{format_size(group.size)}"
            )
    if stats.largest_files:
        yield "\nLargest files (up to 10)"
        largest = set(stats.largest_files)
        sizes = {item.path: item.size for item in result.files if item.path in largest}
        for path in stats.largest_files:
            yield f"  {format_size(sizes[path]):>12}  {path}"
    yield f"\nEmpty files ({len(stats.empty_files)})"
    for path in stats.empty_files:
        yield f"  {path}"
    yield f"\nFiles without line counts ({len(stats.skipped_files)})"
    for item in result.files:
        if item.physical_lines is None:
            yield f"  {item.path} [{item.status}]"
    yield f"\nScan warnings ({len(result.warnings)})"
    for warning in result.warnings:
        yield f"  {warning.path} [{warning.code}] {warning.message}"
    if result.duplicate_groups is not None:
        group_count = len(result.duplicate_groups)
        group_label = "group" if group_count == 1 else "groups"
        copy_label = "copy" if result.redundant_copies == 1 else "copies"
        yield (
            f"\nDuplicates: {group_count} {group_label} | "
            f"{result.redundant_copies} redundant {copy_label} | "
            f"{format_size(result.recoverable_bytes or 0)} recoverable"
        )
        for group in result.duplicate_groups:
            yield f"  {format_size(group.size)} per file"
            for path in group.paths:
                yield f"    {path}"
