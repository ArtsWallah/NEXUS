"""Resource budgets and configurable maintainability thresholds."""
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AnalysisConfig:
    max_source_bytes: int = 512 * 1024
    max_ast_nodes: int = 40_000
    function_lines: int = 50
    parameters: int = 5
    nesting: int = 4
    quality_complexity: int = 10
    file_lines: int = 500
    complexity_bands: tuple[int, int, int] = (5, 10, 20)
    measure_complexity: bool = True

    def __post_init__(self) -> None:
        limits = (
            self.max_source_bytes, self.max_ast_nodes, self.function_lines,
            self.parameters, self.nesting, self.quality_complexity, self.file_lines,
        )
        if any(limit < 0 for limit in limits):
            raise ValueError("Analysis limits must be nonnegative.")
        low, moderate, high = self.complexity_bands
        if not 1 <= low < moderate < high:
            raise ValueError("Complexity bands must be positive and strictly increasing.")
