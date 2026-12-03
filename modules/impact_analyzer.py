"""Change impact analysis via BFS over the REVERSE dependency graph.

If A imports B (A -> B), changing B can break A, so we walk edges backwards
(predecessors) starting from the modified file.
"""
from collections import deque
from dataclasses import asdict, dataclass, field

import networkx as nx


@dataclass
class ImpactResult:
    selected_file: str
    direct: list[str] = field(default_factory=list)
    indirect: list[str] = field(default_factory=list)
    depths: dict[str, int] = field(default_factory=dict)
    chains: dict[str, list[str]] = field(default_factory=dict)  # affected -> ... -> selected
    total_files: int = 0

    @property
    def affected(self) -> list[str]:
        return self.direct + self.indirect

    @property
    def affected_count(self) -> int:
        return len(self.direct) + len(self.indirect)

    @property
    def impact_percentage(self) -> float:
        return round(100 * self.affected_count / self.total_files, 1) if self.total_files else 0.0

    def to_dict(self) -> dict:
        data = asdict(self)
        data.update(affected_count=self.affected_count, impact_percentage=self.impact_percentage)
        return data


def analyze_impact(graph: nx.DiGraph, selected_file: str) -> ImpactResult:
    """BFS (shortest chains) from selected_file along incoming edges."""
    if selected_file not in graph:
        raise KeyError(f"{selected_file} is not part of the project graph")
    result = ImpactResult(selected_file, total_files=graph.number_of_nodes())
    parent: dict[str, str] = {}
    queue = deque([(selected_file, 0)])
    seen = {selected_file}
    while queue:
        node, depth = queue.popleft()
        for dependent in sorted(graph.predecessors(node)):
            if dependent in seen:
                continue
            seen.add(dependent)
            parent[dependent] = node
            result.depths[dependent] = depth + 1
            (result.direct if depth == 0 else result.indirect).append(dependent)
            queue.append((dependent, depth + 1))
    for affected in result.depths:
        chain, cur = [affected], affected
        while cur != selected_file:
            cur = parent[cur]
            chain.append(cur)
        result.chains[affected] = chain  # reads in dependency direction: affected -> ... -> selected
    return result
