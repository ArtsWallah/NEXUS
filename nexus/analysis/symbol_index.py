"""In-memory symbol lookups ordered consistently within a session."""
from collections import defaultdict
from collections.abc import Iterable

from ..models.code_analysis import SymbolInfo


def symbol_order(symbol: SymbolInfo) -> tuple[str, str, str, int, int, str]:
    return (symbol.name.casefold(), symbol.qualified_name,
            symbol.path, symbol.line, symbol.column, symbol.kind)


class SymbolIndex:
    """Index names, qualified names, file paths and kinds without rereading files."""

    def __init__(self, symbols: Iterable[SymbolInfo]) -> None:
        self.symbols = sorted(symbols, key=symbol_order)
        self.by_name: dict[str, list[SymbolInfo]] = defaultdict(list)
        self.by_folded_name: dict[str, list[SymbolInfo]] = defaultdict(list)
        self.by_qualified: dict[str, list[SymbolInfo]] = defaultdict(list)
        self.by_folded_qualified: dict[str, list[SymbolInfo]] = defaultdict(list)
        self.by_file: dict[str, list[SymbolInfo]] = defaultdict(list)
        self.by_kind: dict[str, list[SymbolInfo]] = defaultdict(list)
        for symbol in self.symbols:
            self.by_name[symbol.name].append(symbol)
            self.by_folded_name[symbol.name.casefold()].append(symbol)
            self.by_qualified[symbol.qualified_name].append(symbol)
            self.by_folded_qualified[symbol.qualified_name.casefold()].append(symbol)
            self.by_file[symbol.path].append(symbol)
            self.by_kind[symbol.kind].append(symbol)

    def search(
        self, name: str | None = None, *, file: str | None = None,
        kind: str | None = None, partial: bool = False, ignore_case: bool = False,
        qualified: bool = False,
    ) -> list[SymbolInfo]:
        buckets = []
        if file is not None:
            file = file.replace("\\", "/")
            buckets.append(self.by_file.get(file, []))
        if kind is not None:
            buckets.append(self.by_kind.get(kind, []))
        if name is not None and not partial:
            by_name = self.by_folded_name if ignore_case else self.by_name
            by_qualified = self.by_folded_qualified if ignore_case else self.by_qualified
            key = name.casefold() if ignore_case else name
            buckets.append((by_qualified if qualified else by_name).get(key, []))
        candidates = min(buckets, key=len) if buckets else self.symbols

        def matches(symbol: SymbolInfo) -> bool:
            if (file is not None and file != symbol.path) or (kind is not None and kind != symbol.kind):
                return False
            if name is None:
                return True
            text = symbol.qualified_name if qualified else symbol.name
            query = name
            if ignore_case:
                text, query = text.casefold(), query.casefold()
            return query in text if partial else query == text

        return [symbol for symbol in candidates if matches(symbol)]

    def classes(self, name: str | None = None) -> list[SymbolInfo]:
        return self.search(name, kind="class")

    def functions(self, name: str | None = None) -> list[SymbolInfo]:
        return self.search(name, kind="function")
