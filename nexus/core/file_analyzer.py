"""Collect metadata and count physical lines without retaining contents."""
import codecs
import io
from os import stat_result
from pathlib import Path
from typing import BinaryIO

from ..models.repository import FileMetadata, ScanWarning
from ..utils.constants import CHUNK_SIZE, TEXT_LIMIT
from ..utils.helpers import is_link, utc_timestamp
from .language_detector import LanguageDetector


class _FileChanged(OSError):
    """Signal that the file no longer matches its scanned metadata."""


class FileAnalyzer:
    """Analyze text under a byte limit and retain metadata for skipped files."""

    def __init__(self, max_text_bytes: int = TEXT_LIMIT) -> None:
        if max_text_bytes < 0:
            raise ValueError("Maximum text size must be nonnegative.")
        self.max_text_bytes = max_text_bytes
        self.detector = LanguageDetector()

    def analyze(
        self, path: Path, relative: str, info: stat_result,
    ) -> tuple[FileMetadata, ScanWarning | None]:
        """Return metadata and an optional diagnostic for a regular file."""
        language, category = self.detector.detect(path.name)
        item = FileMetadata(
            path.name, relative, path.suffix.lower(),
            language, category, info.st_size, utc_timestamp(info.st_mtime),
            info.st_size == 0,
        )
        if item.is_empty:
            item.is_binary = category == "binary"
            item.status = "empty"
            item.physical_lines = item.blank_lines = item.nonblank_lines = 0
            return item, None
        if category == "binary":
            item.is_binary = True
            item.status = "binary"
            return item, None
        if item.size > self.max_text_bytes:
            item.status = "too_large"
            return item, ScanWarning(relative, item.status, "Text size limit exceeded.")
        try:
            with path.open("rb") as stream:
                first = stream.read(min(CHUNK_SIZE, item.size))
                sample = first[:8192]
                encoding = "utf-8-sig"
                binary = False
                if sample.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
                    encoding = "utf-32"
                elif sample.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
                    encoding = "utf-16"
                elif any(byte < 32 and byte not in b"\t\n\r\f\v" for byte in sample):
                    binary = True
                if not binary:
                    physical, blank = self._count_lines(
                        stream, first, item.size, encoding,
                    )
            current = path.lstat()
            if is_link(current) or (current.st_size, current.st_mtime_ns) != (
                info.st_size, info.st_mtime_ns,
            ):
                raise _FileChanged
        except UnicodeError:
            item.status = "encoding_error"
            return item, ScanWarning(relative, item.status, "Unsupported or invalid text encoding.")
        except _FileChanged:
            item.status = "changed"
            return item, ScanWarning(relative, item.status, "File changed during analysis.")
        except FileNotFoundError:
            item.status = "missing"
            return item, ScanWarning(relative, item.status, "File disappeared during analysis.")
        except OSError:
            item.status = "unreadable"
            return item, ScanWarning(relative, item.status, "Could not read the file.")
        item.is_binary = binary
        if binary:
            item.language, item.category = "Binary", "binary"
            item.status = "binary"
            return item, None
        item.status = "analyzed"
        item.physical_lines = physical
        item.blank_lines = blank
        item.nonblank_lines = physical - blank
        return item, None

    @staticmethod
    def _count_lines(
        stream: BinaryIO, block: bytes, size: int, encoding: str,
    ) -> tuple[int, int]:
        """Count lines using at most the originally recorded number of bytes."""
        decoder = io.IncrementalNewlineDecoder(
            codecs.getincrementaldecoder(encoding)(), translate=True,
        )
        physical = blank = 0
        remaining = size
        has_tail = nonblank_tail = False
        while block:
            remaining -= len(block)
            parts = decoder.decode(block, final=remaining == 0).split("\n")
            tail = parts.pop()
            for line in parts:
                physical += 1
                blank += not (nonblank_tail or line.strip())
                nonblank_tail = False
            has_tail = bool(tail) if parts else has_tail or bool(tail)
            nonblank_tail = nonblank_tail or bool(tail.strip())
            if remaining == 0:
                return physical + has_tail, blank + (has_tail and not nonblank_tail)
            block = stream.read(min(CHUNK_SIZE, remaining))
        raise _FileChanged
