from modules.graph_builder import (adjacency_list, highly_connected, isolated_modules,
                                   most_connected, node_category, node_metrics)
from tests.conftest import SHOP


def test_edge_direction_means_importer_depends_on_imported(make_graph):
    graph, _ = make_graph({"a.py": "import b\n", "b.py": ""})
    assert graph.has_edge("a.py", "b.py")
    assert not graph.has_edge("b.py", "a.py")


def test_dependency_and_dependent_counts(make_graph):
    graph, _ = make_graph(SHOP)
    metrics = node_metrics(graph)
    assert metrics["database.py"] == {"dependencies": 0, "dependents": 2}
    assert metrics["payment.py"] == {"dependencies": 1, "dependents": 1}
    assert metrics["app.py"] == {"dependencies": 1, "dependents": 0}


def test_isolated_and_hub_detection(make_graph):
    files = {"hub.py": "", "a.py": "import hub\n", "b.py": "import hub\n",
             "c.py": "import hub\n", "alone.py": ""}
    graph, _ = make_graph(files)
    assert isolated_modules(graph) == ["alone.py"]
    assert highly_connected(graph) == ["hub.py"]
    assert node_category(graph, "hub.py") == "hub"
    assert node_category(graph, "alone.py") == "isolated"
    assert node_category(graph, "a.py") == "normal"
    assert most_connected(graph, 1) == [("hub.py", 3)]


def test_adjacency_list_lists_imports(make_graph):
    graph, _ = make_graph(SHOP)
    assert adjacency_list(graph) == {"app.py": ["database.py"], "database.py": [],
                                     "payment.py": ["database.py"], "user.py": ["payment.py"]}
