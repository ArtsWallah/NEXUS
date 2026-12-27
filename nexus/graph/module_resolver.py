"""Resolve module and scoped names using Phase 2 records and lexical blockers."""
from collections import defaultdict
from dataclasses import dataclass

from ..analysis.import_analyzer import ImportAnalyzer
from ..models.code_analysis import AnalysisResult, FileAnalysis, ImportInfo, SymbolInfo
from ..models.graph import Resolution


@dataclass(frozen=True, slots=True)
class Lookup:
    status: Resolution
    explanation: str
    paths: tuple[str, ...] = ()
    symbol: SymbolInfo | None = None
    candidates: tuple[str, ...] = ()
    external: str | None = None


class ModuleResolver:
    """Index repository modules, package initializers, aliases and declarations."""

    def __init__(self, analysis: AnalysisResult) -> None:
        self.files = {file.path: file for file in analysis.files}
        self.layout = ImportAnalyzer(list(self.files), analysis.repository_name)
        self.file_to_module = self.layout.module_by_path
        self.package_initializers = self.layout.initializers
        self.module_to_files: dict[str, list[str]] = defaultdict(list)
        self.symbols: dict[str, SymbolInfo] = {}
        self.names: dict[tuple[str, str | None, str], list[SymbolInfo]] = defaultdict(list)
        self.aliases: dict[tuple[str, str | None, str], list[ImportInfo]] = defaultdict(list)
        self.wildcards: set[tuple[str, str | None]] = set()
        for path, module in self.file_to_module.items():
            self.module_to_files[module].append(path)
        for file in analysis.files:
            for symbol in file.symbols:
                self.symbols[symbol.id] = symbol
                self.names[(file.path, symbol.parent_id, symbol.name)].append(symbol)
            for item in file.imports:
                name = item.alias or item.symbol or (item.module or "").partition(".")[0]
                if name == "*":
                    self.wildcards.add((file.path, item.parent_id))
                elif name:
                    self.aliases[(file.path, item.parent_id, name)].append(item)

    def _conflicting_prefix(self, name: str) -> tuple[str, ...]:
        parts = name.split(".")
        for end in range(1, len(parts)):
            prefix = ".".join(parts[:end])
            paths = self.module_to_files.get(prefix, ())
            if paths and (len(paths) > 1 or prefix not in self.package_initializers):
                return tuple(sorted(paths))
        return ()

    def import_target(self, item: ImportInfo) -> Lookup:
        name = item.absolute_module
        if not name:
            return Lookup("unresolved", "No package base could be inferred.")
        paths = tuple(sorted(self.module_to_files.get(name, ())))
        conflict = self._conflicting_prefix(name)
        if paths and conflict:
            return Lookup("ambiguous", "A non-package or ambiguous parent can shadow the module.",
                          tuple(sorted((*paths, *conflict))))
        if len(paths) > 1:
            return Lookup("ambiguous", "More than one source file matches the module.", paths)
        if item.symbol and item.symbol != "*":
            member = f"{name}.{item.symbol}"
            submodules = tuple(sorted(self.module_to_files.get(member, ())))
            if submodules:
                conflict = self._conflicting_prefix(member)
                if conflict:
                    return Lookup("ambiguous", "A conflicting package prefix can shadow the submodule.",
                                  tuple(sorted(set((*submodules, *conflict)))))
                has_export = bool(paths and (
                    self.names.get((paths[0], None, item.symbol))
                    or self.aliases.get((paths[0], None, item.symbol))
                    or (paths[0], None) in self.wildcards
                    or (self.files[paths[0]].bindings is not None
                        and item.symbol in self.files[paths[0]].bindings.blockers.get(None, ()))
                ))
                if len(submodules) > 1 or has_export:
                    options = tuple(sorted(set((*paths, *submodules)))) if has_export else submodules
                    return Lookup("ambiguous", "A package export or multiple submodule paths match.", options)
                return Lookup("inferred", "From-import matches a discovered submodule.", submodules)
        if paths:
            return Lookup("resolved", "Import module matches one repository source file.", paths)
        if name in self.layout.modules:
            return Lookup("unresolved", "Namespace candidate has no concrete source file.")
        return Lookup("unresolved", "No matching local module file was discovered.")

    def _lexical_scopes(self, file: FileAnalysis, origin: str | None):
        current = origin
        while current is not None:
            parent, kind = file.bindings.parents.get(current, (None, "")) if file.bindings else (None, "")
            if current == origin or kind != "class":
                yield current
            current = parent
        yield None

    def _binding(
        self, file: FileAnalysis, scope: str | None, name: str,
    ) -> tuple[list[SymbolInfo], list[ImportInfo], str | None]:
        if file.bindings is None:
            return [], [], "Lexical binding facts were not collected."
        if name in file.bindings.blockers.get(scope, ()):
            return [], [], "A variable binding, assignment or scope declaration can shadow the name."
        symbol = self.symbols.get(scope or "")
        if symbol and any(parameter.name == name for parameter in symbol.parameters):
            return [], [], "A parameter shadows the name."
        if (file.path, scope) in self.wildcards:
            return [], [], "A wildcard import can change the binding."
        key = (file.path, scope, name)
        return self.names.get(key, []), self.aliases.get(key, []), None

    def _member(self, path: str, symbol: SymbolInfo | None, parts: list[str]) -> Lookup:
        for part in parts:
            if symbol is not None and symbol.kind != "class":
                return Lookup("dynamic", "Attribute target requires runtime receiver information.")
            scope = symbol.id if symbol is not None else None
            definitions, aliases, blocker = self._binding(self.files[path], scope, part)
            if blocker:
                return Lookup("unresolved", blocker)
            if len(definitions) + len(aliases) > 1:
                return Lookup("ambiguous", "Multiple declarations can bind this member.",
                              candidates=tuple(item.id for item in definitions))
            if not definitions:
                return Lookup("unresolved", "No unique directly defined member was found.")
            symbol = definitions[0]
        if symbol is None:
            return Lookup("unresolved", "Expression identifies a module instead of a declaration.")
        return Lookup("inferred", "A unique declaration matches the static binding.", symbol=symbol)

    def _from_alias(self, item: ImportInfo, parts: list[str]) -> Lookup:
        if item.symbol is None and item.alias is None:
            prefix = (item.module or "").split(".")[1:]
            if parts[:len(prefix)] != prefix:
                return Lookup("unresolved", "The dotted access is not covered by this import.")
            parts = parts[len(prefix):]
        target = self.import_target(item)
        if len(target.paths) != 1 or target.status not in {"resolved", "inferred"}:
            if (target.status == "unresolved" and item.absolute_module
                    and item.classification in {"standard_library", "probable_third_party"}):
                suffix = [item.symbol, *parts] if item.symbol else parts
                external = ".".join([item.absolute_module, *suffix]) if suffix else None
                return Lookup("unresolved", "The imported module is outside the local source index.",
                              external=external)
            return target
        path = target.paths[0]
        if item.symbol is not None and target.status == "resolved":
            parts = [item.symbol, *parts]
        return self._member(path, None, parts)

    def resolve_expression(
        self, file: FileAnalysis, origin: str | None, expression: str, line: int,
        column: int = 0,
    ) -> Lookup:
        root, *parts = expression.split(".")
        if file.bindings and any(
            ".".join([root, *parts[:end]]) in file.bindings.mutations
            for end in range(1, len(parts) + 1)
        ):
            return Lookup("unresolved", "An attribute assignment may overwrite this target.")
        for scope in self._lexical_scopes(file, origin):
            definitions, aliases, blocker = self._binding(file, scope, root)
            if blocker:
                return Lookup("unresolved", blocker)
            if not definitions and not aliases:
                continue
            if len(definitions) + len(aliases) > 1:
                return Lookup("ambiguous", "Multiple visible declarations bind the name.",
                              candidates=tuple(item.id for item in definitions))
            binding = definitions[0] if definitions else aliases[0]
            if scope == origin and (binding.line, binding.column) >= (line, column):
                return Lookup("unresolved", "The declaration may not exist at this source location.")
            if aliases:
                return self._from_alias(aliases[0], parts)
            return self._member(file.path, definitions[0], parts)
        return Lookup("unresolved", "No matching declaration was found in the visible scopes.")

    def receiver_method(self, file: FileAnalysis, caller: SymbolInfo, name: str) -> Lookup:
        if file.bindings is None:
            return Lookup("unresolved", "Lexical binding facts were not collected.")
        receiver, dot, method = name.partition(".")
        expected = {"method": "self", "class_method": "cls"}.get(caller.kind)
        if (not dot or "." in method or receiver != expected or not caller.parameters
                or caller.parameters[0].name != receiver
                or caller.parameters[0].kind not in {"positional_only", "positional_or_keyword"}
                or receiver in file.bindings.blockers.get(caller.id, ())
                or self.aliases.get((file.path, caller.id, receiver))
                or self.names.get((file.path, caller.id, receiver))
                or (file.path, caller.id) in self.wildcards
                or name in file.bindings.mutations):
            return Lookup("dynamic", "Receiver or method may be bound dynamically.")
        owner = self.symbols.get(caller.parent_id or "")
        if owner is None:
            return Lookup("unresolved", "No owning class was found.")
        return self._member(file.path, owner, [method])
