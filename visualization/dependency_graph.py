"""Interactive PyVis rendering of the dependency graph (A imports B => arrow A -> B)."""
import json
from pathlib import PurePosixPath

import networkx as nx
from pyvis.network import Network

from modules.graph_builder import node_category
from modules.impact_analyzer import ImpactResult

COLORS = {
    "normal": "#3B82F6", "hub": "#7C3AED", "isolated": "#9CA3AF",
    "selected": "#F59E0B", "dependency": "#14B8A6", "dependent": "#F87171",
    "direct": "#EF4444", "indirect": "#FB923C",
}
LEGEND = [("Ordinary file", COLORS["normal"]), ("Highly connected file", COLORS["hub"]),
          ("Isolated file", COLORS["isolated"]), ("Selected file", COLORS["selected"]),
          ("Imported by selected", COLORS["dependency"]), ("Imports selected", COLORS["dependent"]),
          ("Directly affected", COLORS["direct"]), ("Indirectly affected", COLORS["indirect"])]

_OPTIONS = {
    "interaction": {"hover": True, "navigationButtons": True, "zoomView": True, "dragNodes": True},
    "physics": {"solver": "forceAtlas2Based", "stabilization": {"iterations": 150}},
    "edges": {"smooth": {"type": "dynamic"}, "arrows": {"to": {"enabled": True, "scaleFactor": 0.6}}},
    "nodes": {"font": {"size": 14, "color": "#1F2937"}},
}


def _label(path: str) -> str:
    p = PurePosixPath(path)
    return f"{p.parent.name}/{p.name}" if p.name == "__init__.py" and p.parent.name else p.name


def _node_color(graph: nx.DiGraph, node: str, selected: str | None,
                impact: ImpactResult | None) -> str:
    if node == selected:
        return COLORS["selected"]
    if impact and node in impact.depths:
        return COLORS["direct"] if impact.depths[node] == 1 else COLORS["indirect"]
    if selected and not impact:
        if graph.has_edge(selected, node):
            return COLORS["dependency"]
        if graph.has_edge(node, selected):
            return COLORS["dependent"]
    return COLORS[node_category(graph, node)]


def render_graph_html(graph: nx.DiGraph, selected: str | None = None,
                      impact: ImpactResult | None = None, height: int = 650) -> str | None:
    """Return standalone interactive HTML, or None if the graph has no nodes."""
    if graph.number_of_nodes() == 0:
        return None
    net = Network(height=f"{height}px", width="100%", directed=True, bgcolor="#FFFFFF",
                  font_color="#1F2937", cdn_resources="in_line")
    for node in sorted(graph.nodes):
        title = (f"{node}\nImports: {graph.out_degree(node)} file(s)\n"
                 f"Imported by: {graph.in_degree(node)} file(s)")
        net.add_node(node, label=_label(node), title=title, shape="dot",
                     size=14 + min(20, 4 * graph.degree(node)),
                     color=_node_color(graph, node, selected, impact))
    chain_nodes = (set(impact.depths) | {impact.selected_file}) if impact else set()
    for source, target in sorted(graph.edges):
        on_path = (selected in (source, target)) or (source in chain_nodes and target in chain_nodes)
        net.add_edge(source, target, color="#1D4ED8" if on_path else "#CBD5E1",
                     width=2.5 if on_path else 1.2)
    net.set_options(json.dumps(_OPTIONS))
    return net.generate_html()
