"""Server-owned workspace configuration and conservative resource ceilings."""
import os
from dataclasses import dataclass, fields
from pathlib import Path

from ..core.discovery import InventoryBudget


@dataclass(frozen=True, slots=True)
class Settings:
    workspace_roots: tuple[Path, ...] = ()
    page_size: int = 50
    max_page_size: int = 200
    max_graph_page_size: int = 50
    max_evidence: int = 4
    max_cycle_preview: int = 12
    max_projects: int = 4
    max_operations: int = 1
    max_entries: int = 5_000
    max_files: int = 1_000
    max_repository_bytes: int = 256 * 1024 * 1024
    max_text_bytes: int = 512 * 1024
    max_source_bytes: int = 256 * 1024
    max_ast_nodes: int = 20_000
    max_analysis_records: int = 20_000
    max_graph_nodes: int = 5_000
    max_graph_edges: int = 10_000
    max_depth: int = 50
    max_body_bytes: int = 16 * 1024

    def __post_init__(self) -> None:
        limits = (
            self.page_size, self.max_page_size, self.max_graph_page_size, self.max_evidence,
            self.max_cycle_preview, self.max_projects, self.max_operations, self.max_entries,
            self.max_files, self.max_repository_bytes, self.max_text_bytes, self.max_source_bytes,
            self.max_ast_nodes, self.max_analysis_records, self.max_graph_nodes,
            self.max_graph_edges, self.max_depth, self.max_body_bytes,
        )
        if any(limit < 1 for limit in limits):
            raise ValueError("API settings limits must be positive.")

    @property
    def inventory(self) -> InventoryBudget:
        return InventoryBudget(self.max_entries, self.max_files, self.max_repository_bytes)

    @classmethod
    def from_environment(cls) -> "Settings":
        raw = os.environ.get("NEXUS_WORKSPACE_ROOTS", "")
        roots = tuple(Path(item.strip()) for item in raw.split(os.pathsep) if item.strip())
        overrides = {}
        for setting in fields(cls):
            if setting.name == "workspace_roots":
                continue
            name = f"NEXUS_{setting.name.upper()}"
            value = os.environ.get(name)
            if value is not None:
                try:
                    overrides[setting.name] = int(value)
                except ValueError:
                    raise ValueError(f"{name} must be a positive integer.") from None
        return cls(workspace_roots=roots, **overrides)
