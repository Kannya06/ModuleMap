"""Circular dependency detection.

Algorithm: a directed cycle can only exist inside a strongly connected
component (SCC) with more than one node. NetworkX finds SCCs with a
non-recursive Tarjan/Kosaraju-style DFS in O(V + E). Within each SCC we
enumerate elementary cycles with Johnson's algorithm (nx.simple_cycles).
Because a dense SCC can contain exponentially many cycles, enumeration is
capped (config.MAX_CYCLES_REPORTED) and flagged as truncated.
"""
from dataclasses import dataclass, field
from itertools import islice

import networkx as nx

import config


@dataclass
class CycleReport:
    cycles: list[list[str]] = field(default_factory=list)       # each starts at its smallest node
    components: list[list[str]] = field(default_factory=list)   # SCCs with size > 1
    truncated: bool = False

    @property
    def count(self) -> int:
        return len(self.cycles)

    @property
    def files_involved(self) -> list[str]:
        return sorted({f for comp in self.components for f in comp})


def _canonical(cycle: list[str]) -> list[str]:
    """Rotate so the lexicographically smallest file comes first (stable output)."""
    start = cycle.index(min(cycle))
    return cycle[start:] + cycle[:start]


def detect_cycles(graph: nx.DiGraph, limit: int = config.MAX_CYCLES_REPORTED) -> CycleReport:
    report = CycleReport()
    components = [sorted(c) for c in nx.strongly_connected_components(graph) if len(c) > 1]
    report.components = sorted(components, key=lambda c: c[0])
    for component in report.components:
        sub = graph.subgraph(component)
        remaining = limit - len(report.cycles)
        if remaining <= 0:
            report.truncated = True
            break
        found = [_canonical(c) for c in islice(nx.simple_cycles(sub), remaining + 1)]
        if len(found) > remaining:
            report.truncated = True
            found = found[:remaining]
        report.cycles += found
    report.cycles.sort(key=lambda c: (len(c), c))
    return report
