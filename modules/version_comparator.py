"""Compare two project versions using set operations on normalised relative paths."""
from dataclasses import dataclass, field

import networkx as nx

from modules.cycle_detector import detect_cycles


@dataclass
class ComparisonResult:
    added_files: list[str] = field(default_factory=list)
    removed_files: list[str] = field(default_factory=list)
    modified_files: list[str] = field(default_factory=list)
    added_dependencies: list[tuple[str, str]] = field(default_factory=list)
    removed_dependencies: list[tuple[str, str]] = field(default_factory=list)
    changed_relationships: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    new_cycles: list[list[str]] = field(default_factory=list)
    resolved_cycles: list[list[str]] = field(default_factory=list)


def compare_versions(old_hashes: dict[str, str], old_graph: nx.DiGraph,
                     new_hashes: dict[str, str], new_graph: nx.DiGraph) -> ComparisonResult:
    """old/new_hashes map project-relative path -> SHA-256; graphs use the same paths."""
    old_files, new_files = set(old_hashes), set(new_hashes)
    common = old_files & new_files
    result = ComparisonResult(
        added_files=sorted(new_files - old_files),
        removed_files=sorted(old_files - new_files),
        modified_files=sorted(p for p in common if old_hashes[p] != new_hashes[p]),
    )
    old_edges, new_edges = set(old_graph.edges), set(new_graph.edges)
    result.added_dependencies = sorted(new_edges - old_edges)
    result.removed_dependencies = sorted(old_edges - new_edges)

    for path in sorted(common):
        old_out, new_out = set(old_graph.successors(path)), set(new_graph.successors(path))
        if old_out != new_out:
            result.changed_relationships[path] = {"added": sorted(new_out - old_out),
                                                  "removed": sorted(old_out - new_out)}

    old_cycles = {tuple(c) for c in detect_cycles(old_graph).cycles}
    new_cycles = {tuple(c) for c in detect_cycles(new_graph).cycles}
    result.new_cycles = [list(c) for c in sorted(new_cycles - old_cycles)]
    result.resolved_cycles = [list(c) for c in sorted(old_cycles - new_cycles)]
    return result
