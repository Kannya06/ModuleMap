import config
from modules.graph_builder import build_graph
from modules.cycle_detector import detect_cycles
from modules.health_score import calculate_health
from modules.dependency_extractor import extract_dependencies
from modules.project_parser import scan_project


def edges(graph):
    return sorted(graph.edges)


def test_specification_example(make_graph):
    graph, _ = make_graph({
        "app.py": "import database\nimport authentication\nfrom utils import helpers\n",
        "payment.py": "import database\n", "database.py": "", "authentication.py": "",
        "utils/__init__.py": "", "utils/helpers.py": "",
    })
    assert edges(graph) == [("app.py", "authentication.py"), ("app.py", "database.py"),
                            ("app.py", "utils/helpers.py"), ("payment.py", "database.py")]


def test_from_import_of_attribute_links_to_package_init(make_graph):
    graph, _ = make_graph({"a.py": "from pkg import thing\n", "pkg/__init__.py": "thing = 1\n"})
    assert edges(graph) == [("a.py", "pkg/__init__.py")]


def test_relative_imports(make_graph):
    graph, result = make_graph({
        "pkg/__init__.py": "", "pkg/a.py": "from . import b\nfrom .c import x\n",
        "pkg/b.py": "", "pkg/c.py": "x = 1\n",
        "pkg/sub/d.py": "from ..top import y\n", "pkg/top.py": "y = 1\n",
    })
    assert edges(graph) == [("pkg/a.py", "pkg/b.py"), ("pkg/a.py", "pkg/c.py"),
                            ("pkg/sub/d.py", "pkg/top.py")]
    assert {d.dep_type for d in result.dependencies} == {"relative"}


def test_relative_import_above_project_root_is_unresolved(make_graph):
    graph, result = make_graph({"a.py": "from .. import nothing\n"})
    assert graph.number_of_edges() == 0
    assert result.unresolved == {"a.py": [".."]}


def test_stdlib_and_external_imports_are_not_project_files(make_graph):
    graph, result = make_graph({"a.py": "import os\nimport json\nimport requests\nfrom numpy import array\n"})
    assert graph.number_of_edges() == 0
    assert result.external_imports == {"a.py": ["numpy", "requests"]}
    assert result.unresolved == {}


def test_syntax_error_does_not_stop_analysis(make_graph):
    graph, result = make_graph({"bad.py": "def (:\n", "ok.py": "import helper\n", "helper.py": ""})
    assert "bad.py" in result.syntax_errors
    assert edges(graph) == [("ok.py", "helper.py")]


def test_null_bytes_are_handled(make_graph):
    _, result = make_graph({"weird.py": b"import os\x00\n"})
    assert "weird.py" in result.syntax_errors


def test_duplicate_imports_create_one_dependency(make_graph):
    graph, result = make_graph({
        "a.py": "import b\nfrom b import f\n\ndef g():\n    import b\n", "b.py": "def f(): pass\n"})
    assert len(result.dependencies) == 1
    assert edges(graph) == [("a.py", "b.py")]


def test_imports_inside_functions_are_found(make_graph):
    graph, _ = make_graph({"a.py": "def f():\n    import b\n", "b.py": ""})
    assert edges(graph) == [("a.py", "b.py")]


def test_script_style_sibling_import(make_graph):
    graph, _ = make_graph({"src/main.py": "import helper\n", "src/helper.py": ""})
    assert edges(graph) == [("src/main.py", "src/helper.py")]


def test_sample_project_end_to_end():
    project = scan_project(config.BASE_DIR / "sample_project", "sample")
    result = extract_dependencies(project.root, project.file_paths)
    graph = build_graph(project.file_paths, result.dependencies)
    assert sorted(project.file_paths) == [
        "app.py", "authentication.py", "database.py", "payment.py",
        "utils/__init__.py", "utils/helpers.py"]
    assert edges(graph) == [
        ("app.py", "authentication.py"), ("app.py", "database.py"), ("app.py", "payment.py"),
        ("app.py", "utils/helpers.py"), ("authentication.py", "database.py"),
        ("authentication.py", "utils/helpers.py"), ("database.py", "utils/helpers.py"),
        ("payment.py", "authentication.py"), ("payment.py", "database.py"),
        ("payment.py", "utils/helpers.py")]
    assert detect_cycles(graph).count == 0
    assert calculate_health(graph, detect_cycles(graph)).score == 73.7
