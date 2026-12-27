"""Bound diagram output for large graphs."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GraphConfig:
    max_export_nodes: int = 100

    def __post_init__(self) -> None:
        if self.max_export_nodes < 0:
            raise ValueError("Maximum export nodes must be nonnegative.")
