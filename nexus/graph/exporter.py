"""Serialize bounded induced graphs without accepting repository syntax."""
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from ..models.graph import GraphEdge, GraphNode
from .config import GraphConfig
from .directed_graph import DirectedGraph

_SAFE_MERMAID = re.compile(r"[^A-Za-z0-9 ._:/-]")


@dataclass(slots=True)
class GraphExport:
    graph_type: str
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    requested_nodes: int
    omitted_nodes: int


def select_export(
    graph: DirectedGraph, graph_type: str, config: GraphConfig,
    selection: Iterable[str] | None = None,
) -> GraphExport:
    if selection is None:
        selected = list(graph.ids())
    else:
        selected = sorted(set(selection))
        missing = [node for node in selected if not graph.has_node(node)]
        if missing:
            raise ValueError(f"Unknown export node {missing[0]!r}.")
    limited = selected[:config.max_export_nodes]
    induced = graph.subgraph(limited)
    return GraphExport(
        graph_type, list(induced.nodes()), list(induced.edges()), len(selected),
        len(selected) - len(limited),
    )


def mermaid_label(value: str) -> str:
    """Percent-encode unsafe UTF-8 bytes so labels cannot add Mermaid tokens."""
    return _SAFE_MERMAID.sub(
        lambda match: "".join(f"%{byte:02X}" for byte in match[0].encode("utf-8", "surrogatepass")),
        value,
    )


def dot_label(value: str) -> str:
    """Quote DOT text including backslashes, quotes, newlines and other controls."""
    output = []
    for char in value:
        if char in {'"', '\\'}:
            output.extend(('\\', char))
        elif char in {"\n", "\r", "\t"}:
            output.append({"\n": "\\n", "\r": "\\r", "\t": "\\t"}[char])
        elif ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF:
            output.append(f"%{ord(char):02X}")
        else:
            output.append(char)
    return '"' + "".join(output) + '"'


def diagram(export: GraphExport, *, format: str) -> Iterator[str]:
    """Yield a Mermaid or DOT diagram with generated identifiers."""
    if format not in {"mermaid", "dot"}:
        raise ValueError("Unknown diagram format.")
    identifiers = {node.id: f"n{index}" for index, node in enumerate(export.nodes)}
    if format == "mermaid":
        yield "flowchart LR"
        if export.omitted_nodes:
            yield f'  truncation["Truncated: {export.omitted_nodes} nodes omitted"]'
        for node in export.nodes:
            label = node.label if node.path in {node.label, None} else f"{node.label} ({node.path})"
            yield f'  {identifiers[node.id]}["{mermaid_label(label)}"]'
        for edge in export.edges:
            yield f"  {identifiers[edge.source]} -->|{edge.relationship}| {identifiers[edge.target]}"
    else:
        yield "digraph nexus {"
        if export.omitted_nodes:
            yield f'  label="Truncated: {export.omitted_nodes} nodes omitted";'
        for node in export.nodes:
            label = node.label if node.path in {node.label, None} else f"{node.label} ({node.path})"
            yield f"  {identifiers[node.id]} [label={dot_label(label)}];"
        for edge in export.edges:
            yield (f"  {identifiers[edge.source]} -> {identifiers[edge.target]} "
                   f"[label={dot_label(edge.relationship)}];")
        yield "}"
