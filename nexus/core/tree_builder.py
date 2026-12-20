"""Render a tree from scan paths without traversing the filesystem again."""
from collections import defaultdict
from collections.abc import Iterator

from ..models.repository import ScanResult
from ..utils.helpers import format_size


class TreeBuilder:
    """Yield tree lines using an explicit stack, with optional file sizes."""

    def lines(
        self, result: ScanResult, *, max_depth: int | None = None,
        show_sizes: bool = False, ascii_only: bool = False,
    ) -> Iterator[str]:
        if max_depth is not None and max_depth < 0:
            raise ValueError("Tree depth must be nonnegative.")
        yield result.repository_name
        if max_depth == 0:
            return
        children: dict[str, list[tuple[str, str, int | None]]] = defaultdict(list)
        for path in result.directories:
            if max_depth is None or path.count("/") < max_depth:
                parent, _, name = path.rpartition("/")
                children[parent].append((name, path, None))
        for item in result.files:
            if max_depth is None or item.path.count("/") < max_depth:
                parent, _, name = item.path.rpartition("/")
                children[parent].append((name, item.path, item.size))
        for siblings in children.values():
            siblings.sort(key=lambda entry: (entry[0].casefold(), entry[0]))

        branch, end, vertical = ("|-- ", "`-- ", "|   ") if ascii_only else (
            "├── ", "└── ", "│   ",
        )
        root_children = children[""]
        stack = [(enumerate(root_children), len(root_children))]
        prefix: list[str] = []
        while stack:
            siblings, count = stack[-1]
            child = next(siblings, None)
            if child is None:
                stack.pop()
                if prefix:
                    prefix.pop()
                continue
            index, (name, path, size) = child
            last = index == count - 1
            label = name + "/" if size is None else name
            if size is not None and show_sizes:
                label += f" ({format_size(size)})"
            yield "".join(prefix) + (end if last else branch) + label
            if size is None and path in children:
                prefix.append("    " if last else vertical)
                nested = children[path]
                stack.append((enumerate(nested), len(nested)))
