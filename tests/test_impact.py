import pytest

from modules.impact_analyzer import analyze_impact
from modules.testing_recommender import recommend_tests
from tests.conftest import SHOP


def test_direct_and_indirect_impact(make_graph):
    graph, _ = make_graph(SHOP)
    result = analyze_impact(graph, "database.py")
    assert result.direct == ["app.py", "payment.py"]
    assert result.indirect == ["user.py"]
    assert result.affected_count == 3
    assert result.impact_percentage == 75.0
    assert result.chains["user.py"] == ["user.py", "payment.py", "database.py"]
    assert result.depths == {"app.py": 1, "payment.py": 1, "user.py": 2}


def test_files_imported_by_selection_are_not_affected(make_graph):
    graph, _ = make_graph(SHOP)
    result = analyze_impact(graph, "payment.py")
    assert result.affected == ["user.py"]   # database.py is a dependency, not a dependent


def test_leaf_importer_affects_nothing(make_graph):
    graph, _ = make_graph(SHOP)
    result = analyze_impact(graph, "app.py")
    assert result.affected == [] and result.impact_percentage == 0.0


def test_impact_terminates_on_cycles(make_graph):
    graph, _ = make_graph({"a.py": "import b\n", "b.py": "import a\n", "c.py": "import a\n"})
    result = analyze_impact(graph, "a.py")
    assert sorted(result.affected) == ["b.py", "c.py"]   # a.py itself is excluded


def test_unknown_file_raises(make_graph):
    graph, _ = make_graph(SHOP)
    with pytest.raises(KeyError):
        analyze_impact(graph, "missing.py")


def test_report_is_json_serialisable(make_graph):
    import json
    graph, _ = make_graph(SHOP)
    json.dumps(analyze_impact(graph, "database.py").to_dict())


def test_testing_recommendations_are_ranked_and_deterministic(make_graph):
    graph, _ = make_graph(SHOP)
    recs = recommend_tests(graph, analyze_impact(graph, "database.py"))
    assert [(r.file, r.priority, r.score) for r in recs] == [
        ("payment.py", "High", 75), ("app.py", "High", 70), ("user.py", "Medium", 45)]
    assert recs == recommend_tests(graph, analyze_impact(graph, "database.py"))
