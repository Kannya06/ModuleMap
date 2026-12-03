"""Heuristic, deterministic testing priorities derived from an impact analysis.

score = base(depth) + connectivity
  base:         65 for direct dependents; indirect: 40, 30, 20 ... (min 20) by depth
  connectivity: 5 points per link (in + out edges) of the module, capped at 30
Priority: High >= 70, Medium >= 45, otherwise Low.
Ties are broken by depth, then path, so output is reproducible.
"""
from dataclasses import dataclass

import networkx as nx

from modules.impact_analyzer import ImpactResult

DISCLAIMER = ("Recommendations are heuristic, based only on static import structure. "
              "They do not run tests and cannot guarantee that every regression is found.")


@dataclass
class Recommendation:
    file: str
    priority: str
    score: int
    depth: int
    connections: int
    reason: str


def _priority(score: int) -> str:
    return "High" if score >= 70 else "Medium" if score >= 45 else "Low"


def recommend_tests(graph: nx.DiGraph, impact: ImpactResult) -> list[Recommendation]:
    recs = []
    for path, depth in impact.depths.items():
        base = 65 if depth == 1 else max(20, 40 - 10 * (depth - 2))
        links = graph.degree(path)
        score = base + min(30, 5 * links)
        kind = ("imports the changed file directly" if depth == 1
                else f"is affected indirectly through {depth - 1} intermediate module(s)")
        recs.append(Recommendation(
            path, _priority(score), score, depth, links,
            f"{path} {kind} and has {links} dependency link(s); "
            f"{impact.affected_count} module(s) are affected in total."))
    return sorted(recs, key=lambda r: (-r.score, r.depth, r.file))
