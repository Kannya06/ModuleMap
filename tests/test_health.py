import networkx as nx

from modules.cycle_detector import detect_cycles
from modules.health_score import calculate_health


def score(graph):
    return calculate_health(graph, detect_cycles(graph))


def test_empty_graph_scores_full_marks():
    assert score(nx.DiGraph()).score == 100.0


def test_clean_acyclic_chain_has_no_penalty():
    g = nx.DiGraph([("a", "b"), ("b", "c")])
    report = score(g)
    assert report.score == 100.0 and all(f.penalty == 0 for f in report.factors)


def test_one_cycle_costs_ten_points():
    report = score(nx.DiGraph([("a", "b"), ("b", "c"), ("c", "a")]))
    assert report.score == 90.0
    assert report.factors[0].penalty == 10.0
    assert any("circular" in w.lower() for w in report.warnings)


def test_isolated_modules_penalty():
    g = nx.DiGraph()
    g.add_nodes_from("abcd")
    report = score(g)
    assert report.score == 90.0          # all files isolated -> full 10 point penalty
    assert report.factors[-1].penalty == 10.0


def test_hub_penalty_for_star_graph():
    g = nx.DiGraph([(leaf, "hub") for leaf in "abcd"])
    report = score(g)
    assert report.factors[2].penalty == 8.0   # 1 hub of 5 files -> 40 * 0.2
    assert report.score == 92.0


def test_long_chain_penalty():
    g = nx.DiGraph([(str(i), str(i + 1)) for i in range(6)])   # chain depth 6
    assert score(g).factors[3].penalty == 9.0                  # (6 - 3) * 3


def test_score_is_bounded_and_equals_sum_of_penalties():
    dense = nx.relabel_nodes(nx.complete_graph(6, create_using=nx.DiGraph), lambda n: f"f{n}.py")
    report = score(dense)
    assert 0 <= report.score <= 100
    assert report.score == round(max(0, 100 - sum(f.penalty for f in report.factors)), 1)


def test_scoring_is_deterministic():
    g = nx.DiGraph([("a", "b"), ("b", "a"), ("c", "a")])
    assert score(g).score == score(g).score
