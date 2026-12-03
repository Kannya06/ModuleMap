"""Directed dependency graph. Convention: if A imports B, the edge is A -> B."""
import networkx as nx

import config
from modules.dependency_extractor import Dependency


def build_graph(file_paths: list[str], dependencies: list[Dependency]) -> nx.DiGraph:
    """Nodes are project-relative file paths; edges are internal imports."""
    graph = nx.DiGraph()
    graph.add_nodes_from(sorted(file_paths))
    for dep in dependencies:
        if dep.source in graph and dep.target in graph:
            graph.add_edge(dep.source, dep.target, dep_type=dep.dep_type)
    return graph


def node_metrics(graph: nx.DiGraph) -> dict[str, dict[str, int]]:
    """Per-file counts: dependencies (out-edges) and dependents (in-edges)."""
    return {n: {"dependencies": graph.out_degree(n), "dependents": graph.in_degree(n)}
            for n in graph.nodes}


def isolated_modules(graph: nx.DiGraph) -> list[str]:
    return sorted(n for n in graph.nodes if graph.degree(n) == 0)


def is_hub(graph: nx.DiGraph, node: str) -> bool:
    return graph.degree(node) >= config.HUB_MIN_DEGREE


def highly_connected(graph: nx.DiGraph) -> list[str]:
    return sorted((n for n in graph.nodes if is_hub(graph, n)),
                  key=lambda n: (-graph.degree(n), n))


def most_connected(graph: nx.DiGraph, top_n: int = 5) -> list[tuple[str, int]]:
    ranked = sorted(graph.nodes, key=lambda n: (-graph.degree(n), n))
    return [(n, graph.degree(n)) for n in ranked[:top_n] if graph.degree(n) > 0]


def node_category(graph: nx.DiGraph, node: str) -> str:
    """'isolated', 'hub' or 'normal' - used for graph styling."""
    if graph.degree(node) == 0:
        return "isolated"
    return "hub" if is_hub(graph, node) else "normal"


def adjacency_list(graph: nx.DiGraph) -> dict[str, list[str]]:
    """The underlying representation: file -> sorted list of files it imports."""
    return {n: sorted(graph.successors(n)) for n in sorted(graph.nodes)}
