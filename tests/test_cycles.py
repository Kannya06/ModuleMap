import networkx as nx

from modules.cycle_detector import detect_cycles


def graph_of(*edges):
    g = nx.DiGraph()
    g.add_edges_from(edges)
    return g


def test_simple_three_file_cycle(make_graph):
    graph, _ = make_graph({"a.py": "import b\n", "b.py": "import c\n", "c.py": "import a\n"})
    report = detect_cycles(graph)
    assert report.cycles == [["a.py", "b.py", "c.py"]]
    assert report.components == [["a.py", "b.py", "c.py"]]
    assert report.files_involved == ["a.py", "b.py", "c.py"]


def test_cycle_is_canonical_regardless_of_start():
    report = detect_cycles(graph_of(("c", "a"), ("a", "b"), ("b", "c")))
    assert report.cycles == [["a", "b", "c"]]


def test_acyclic_graph_has_no_cycles(make_graph):
    graph, _ = make_graph({"a.py": "import b\n", "b.py": "import c\n", "c.py": ""})
    report = detect_cycles(graph)
    assert report.count == 0 and report.components == [] and not report.truncated


def test_multiple_independent_cycles():
    report = detect_cycles(graph_of(("a", "b"), ("b", "a"), ("c", "d"), ("d", "c"), ("x", "a")))
    assert report.cycles == [["a", "b"], ["c", "d"]]
    assert len(report.components) == 2
    assert "x" not in report.files_involved


def test_overlapping_cycles_in_one_component():
    report = detect_cycles(graph_of(("a", "b"), ("b", "c"), ("c", "a"), ("a", "c")))
    assert report.cycles == [["a", "c"], ["a", "b", "c"]]
    assert len(report.components) == 1


def test_enumeration_cap_is_reported():
    complete = nx.complete_graph(5, create_using=nx.DiGraph)
    report = detect_cycles(complete, limit=3)
    assert report.count == 3 and report.truncated
