"""Transparent, deterministic project health score (structural heuristic).

Score = 100 - sum(penalties). Penalty caps add up to exactly 100:

  1. Circular dependencies   max 30   10 points per detected cycle
  2. Module coupling         max 25   12.5 points per unit of average
                                      dependencies-per-file above 2
  3. Highly connected files  max 20   40 x (share of files that are hubs)
  4. Dependency complexity   max 15   3 points per level of longest import
                                      chain beyond 3 (cycles collapsed first)
  5. Isolated modules        max 10   20 x (share of files with no links)

This measures structure only; it is not a measure of software quality.
"""
from dataclasses import dataclass, field

import networkx as nx

from modules.cycle_detector import CycleReport
from modules.graph_builder import highly_connected, isolated_modules

METHOD_NOTE = (
    "The score starts at 100 and loses points for five structural factors: "
    "circular dependencies (up to 30), average coupling (up to 25), highly connected "
    "hub files (up to 20), longest dependency chain (up to 15) and isolated files "
    "(up to 10). It is a structural heuristic, not a definitive measure of software quality."
)


@dataclass
class Factor:
    name: str
    penalty: float
    max_penalty: int
    value: str
    explanation: str


@dataclass
class HealthReport:
    score: float = 100.0
    factors: list[Factor] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        return "Healthy" if self.score >= 80 else "Moderate" if self.score >= 60 else "At risk"


def _longest_chain(graph: nx.DiGraph) -> int:
    condensed = nx.condensation(graph)  # collapses cycles so the graph is a DAG
    return nx.dag_longest_path_length(condensed) if condensed.number_of_nodes() else 0


def calculate_health(graph: nx.DiGraph, cycles: CycleReport) -> HealthReport:
    report = HealthReport()
    n = graph.number_of_nodes()
    if n == 0:
        return report

    avg_deps = graph.number_of_edges() / n
    hubs = highly_connected(graph)
    isolated = isolated_modules(graph)
    chain = _longest_chain(graph)

    penalties = [
        Factor("Circular dependencies", min(30.0, 10.0 * cycles.count), 30,
               f"{cycles.count} cycle(s)", "10 points per detected cycle."),
        Factor("Module coupling", min(25.0, max(0.0, avg_deps - 2) * 12.5), 25,
               f"{avg_deps:.2f} deps/file", "Penalised when files average more than 2 dependencies."),
        Factor("Highly connected modules", min(20.0, 40.0 * len(hubs) / n), 20,
               f"{len(hubs)} of {n} files", "40 points x share of files acting as hubs."),
        Factor("Dependency complexity", min(15.0, max(0, chain - 3) * 3.0), 15,
               f"chain depth {chain}", "3 points per level of import chain beyond 3."),
        Factor("Isolated modules", min(10.0, 20.0 * len(isolated) / n), 10,
               f"{len(isolated)} of {n} files", "20 points x share of files with no links."),
    ]
    for f in penalties:
        f.penalty = round(f.penalty, 1)
    report.factors = penalties
    report.score = round(max(0.0, 100.0 - sum(f.penalty for f in penalties)), 1)

    if cycles.count:
        report.warnings.append(f"{cycles.count} circular dependency chain(s) involve "
                               f"{len(cycles.files_involved)} file(s).")
        report.suggestions.append("Break cycles by moving shared code into a new module or "
                                  "passing dependencies in as arguments instead of importing.")
    if hubs:
        report.warnings.append(f"{len(hubs)} highly connected module(s): "
                               + ", ".join(hubs[:3]) + ("..." if len(hubs) > 3 else ""))
        report.suggestions.append("Split large hub modules into smaller, focused modules so a "
                                  "change touches fewer files.")
    if avg_deps > 2:
        report.suggestions.append("Reduce coupling: have files depend on fewer modules, "
                                  "or introduce a facade for related functionality.")
    if chain > 3:
        report.suggestions.append("Flatten long import chains to make changes easier to trace.")
    if isolated and n > 1:
        report.suggestions.append("Review isolated files: they may be entry points, tests or dead code.")
    if not report.suggestions:
        report.suggestions.append("No structural issues detected. Keep dependencies shallow and acyclic.")
    return report
