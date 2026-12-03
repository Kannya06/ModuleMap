import networkx as nx

from modules.version_comparator import compare_versions


def graph(nodes, edges):
    g = nx.DiGraph()
    g.add_nodes_from(nodes)
    g.add_edges_from(edges)
    return g


OLD = graph(["app.py", "db.py", "legacy.py"], [("app.py", "db.py"), ("legacy.py", "db.py")])
OLD_HASHES = {"app.py": "h1", "db.py": "h2", "legacy.py": "h3"}
NEW = graph(["app.py", "db.py", "cache.py"], [("app.py", "cache.py"), ("cache.py", "db.py")])
NEW_HASHES = {"app.py": "h1x", "db.py": "h2", "cache.py": "h4"}


def test_files_and_dependencies_diff():
    result = compare_versions(OLD_HASHES, OLD, NEW_HASHES, NEW)
    assert result.added_files == ["cache.py"]
    assert result.removed_files == ["legacy.py"]
    assert result.modified_files == ["app.py"]
    assert result.added_dependencies == [("app.py", "cache.py"), ("cache.py", "db.py")]
    assert result.removed_dependencies == [("app.py", "db.py"), ("legacy.py", "db.py")]
    assert result.changed_relationships == {"app.py": {"added": ["cache.py"], "removed": ["db.py"]}}
    assert result.new_cycles == []


def test_newly_introduced_and_resolved_cycles():
    cyclic = NEW.copy()
    cyclic.add_edge("db.py", "app.py")
    introduced = compare_versions(NEW_HASHES, NEW, NEW_HASHES, cyclic)
    assert introduced.new_cycles == [["app.py", "cache.py", "db.py"]]
    assert introduced.resolved_cycles == []
    resolved = compare_versions(NEW_HASHES, cyclic, NEW_HASHES, NEW)
    assert resolved.resolved_cycles == [["app.py", "cache.py", "db.py"]]
    assert resolved.new_cycles == []


def test_identical_versions_have_no_differences():
    result = compare_versions(OLD_HASHES, OLD, OLD_HASHES, OLD)
    assert not any([result.added_files, result.removed_files, result.modified_files,
                    result.added_dependencies, result.removed_dependencies,
                    result.changed_relationships, result.new_cycles])


def test_comparison_of_real_extracted_projects(make_graph):
    old, _ = make_graph({"a.py": "import b\n", "b.py": ""})
    new = old.copy()
    new.add_edge("b.py", "a.py")
    result = compare_versions({"a.py": "1", "b.py": "2"}, old, {"a.py": "1", "b.py": "3"}, new)
    assert result.modified_files == ["b.py"]
    assert result.added_dependencies == [("b.py", "a.py")]
    assert result.new_cycles == [["a.py", "b.py"]]
