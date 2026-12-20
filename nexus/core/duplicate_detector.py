"""Find equal-size files with matching SHA-256 digests."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from stat import S_ISREG

from ..models.repository import DuplicateGroup, FileMetadata, ScanWarning
from ..utils.constants import CHUNK_SIZE
from ..utils.helpers import is_link, utc_timestamp


class DuplicateDetector:
    """Read only files whose size gives them a potential duplicate."""

    def detect(
        self, root: Path, files: list[FileMetadata], warnings: list[ScanWarning],
    ) -> list[DuplicateGroup]:
        by_size: dict[int, list[FileMetadata]] = defaultdict(list)
        for item in files:
            if item.size:
                by_size[item.size].append(item)

        groups = []
        for size, candidates in by_size.items():
            if len(candidates) < 2:
                continue
            by_hash: dict[str, list[str]] = defaultdict(list)
            for item in candidates:
                path = root / item.path
                try:
                    before = path.lstat()
                    if (is_link(before) or not S_ISREG(before.st_mode)
                            or before.st_size != size
                            or utc_timestamp(before.st_mtime) != item.modified_at):
                        raise OSError
                    digest = sha256()
                    remaining = size
                    with path.open("rb") as stream:
                        while remaining:
                            chunk = stream.read(min(remaining, CHUNK_SIZE))
                            if not chunk:
                                raise OSError
                            digest.update(chunk)
                            remaining -= len(chunk)
                    after = path.lstat()
                    if is_link(after) or (
                        after.st_size, after.st_mtime_ns, after.st_ino, after.st_mode,
                    ) != (
                        size, before.st_mtime_ns, before.st_ino, before.st_mode,
                    ):
                        raise OSError
                except OSError:
                    warnings.append(ScanWarning(
                        item.path, "hash_skipped", "File changed or could not be hashed.",
                    ))
                    continue
                by_hash[digest.hexdigest()].append(item.path)

            for digest, paths in by_hash.items():
                if len(paths) > 1:
                    copies = len(paths) - 1
                    groups.append(DuplicateGroup(
                        digest, size, sorted(paths), copies, copies * size,
                    ))
        return sorted(groups, key=lambda group: (-group.recoverable_bytes, group.paths[0]))
