"""Classify import syntax using discovered paths and standard-library metadata."""
import ast
import sys
from pathlib import PurePosixPath

from ..models.code_analysis import ImportInfo
from .symbol_extractor import Scope

CLASSIFICATIONS = ("standard_library", "local", "probable_third_party", "unresolved")


class ImportAnalyzer:
    """Infer local packages from repository-relative Python paths."""

    def __init__(self, paths: list[str], root_name: str) -> None:
        self.modules: set[str] = set()
        self.packages_by_path: dict[str, tuple[str, ...]] = {}
        self.module_by_path: dict[str, str] = {}
        self.initializers: dict[str, list[str]] = {}
        root_package = any(
            "/" not in path and PurePosixPath(path).stem == "__init__" for path in paths
        ) and root_name.isidentifier()
        src_layout = not any(
            PurePosixPath(path).parent.as_posix() == "src"
            and PurePosixPath(path).stem == "__init__" for path in paths
        )
        for path in paths:
            file = PurePosixPath(path)
            parts = file.parts[:-1]
            if src_layout and parts[:1] == ("src",) and not root_package:
                parts = parts[1:]
            if root_package:
                parts = (root_name, *parts)
            module = parts if file.stem == "__init__" else (*parts, file.stem)
            if all(part.isidentifier() for part in module):
                self.packages_by_path[path] = parts
                if module:
                    name = ".".join(module)
                    self.module_by_path[path] = name
                    if file.stem == "__init__":
                        self.initializers.setdefault(name, []).append(path)
                for end in range(1, len(module) + 1):
                    self.modules.add(".".join(module[:end]))

    def extract(
        self, node: ast.Import | ast.ImportFrom, path: str, scope: Scope,
    ) -> list[ImportInfo]:
        records = []
        for imported in node.names:
            absolute: str | None
            if isinstance(node, ast.Import):
                module, symbol, level = imported.name, None, 0
                absolute = module
            else:
                module, symbol, level = node.module, imported.name, node.level
                absolute = module
                if level:
                    package = self.packages_by_path.get(path, ())
                    absolute = (
                        ".".join((*package[:len(package) - level + 1],
                                  *((module,) if module else ())))
                        if level <= len(package) else None
                    )
            top = absolute.partition(".")[0] if absolute else ""
            if absolute in self.modules:
                classification = "local"
            elif level or not top or top in self.modules:
                classification = "unresolved"
            elif top in sys.stdlib_module_names or top == "__future__":
                classification = "standard_library"
            else:
                classification = "probable_third_party"
            records.append(ImportInfo(
                module, symbol, imported.asname, level, path, node.lineno, scope.name,
                scope.id, classification, absolute,
                bool(top in self.modules and top in sys.stdlib_module_names),
                getattr(imported, "col_offset", node.col_offset),
            ))
        return records
