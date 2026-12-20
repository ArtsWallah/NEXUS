"""Defaults shared by the scanner and command line."""

DEFAULT_EXCLUSIONS = frozenset({
    ".git", ".venv", "venv", "env", "node_modules", "__pycache__",
    "dist", "build", ".pytest_cache", ".mypy_cache", ".idea",
})
TEXT_LIMIT = 2 * 1024 * 1024
CHUNK_SIZE = 64 * 1024
SCHEMA_VERSION = 1
