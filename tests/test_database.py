import pytest

from database import models
from database.db import DatabaseError, get_connection, init_db, transaction


@pytest.fixture
def conn(tmp_path):
    path = tmp_path / "test.db"
    init_db(path)
    connection = get_connection(path)
    yield connection
    connection.close()


def make_project(conn, name="demo", project_hash="h1"):
    with transaction(conn):
        pid, _ = models.add_project(conn, name, project_hash, 2, 1)
        models.add_files(conn, pid, [("a.py", "x" * 64, 10), ("b.py", "y" * 64, 20)])
        models.add_dependencies(conn, pid, [("a.py", "b.py", "import")])
    return pid


def test_init_is_idempotent(tmp_path):
    path = tmp_path / "x.db"
    init_db(path)
    init_db(path)


def test_create_and_read_project_data(conn):
    pid = make_project(conn)
    assert [r["file_path"] for r in models.get_project_files(conn, pid)] == ["a.py", "b.py"]
    dep = models.get_project_dependencies(conn, pid)[0]
    assert (dep["source_file"], dep["target_file"], dep["dependency_type"]) == ("a.py", "b.py", "import")


def test_duplicate_project_hash_reuses_row(conn):
    with transaction(conn):
        first = models.add_project(conn, "p", "same", 1, 0)
        second = models.add_project(conn, "p again", "same", 1, 0)
    assert first[1] is True and second == (first[0], False)


def test_analysis_history_and_impact_report_round_trip(conn):
    pid = make_project(conn)
    with transaction(conn):
        aid = models.add_analysis(conn, pid, 1, 0, 87.5)
        models.add_impact_report(conn, aid, "b.py", 1, 50.0, {"direct": ["a.py"], "indirect": []})
    history = models.list_history(conn)
    assert history[0]["project_name"] == "demo" and history[0]["health_score"] == 87.5
    report = models.list_impact_reports(conn, aid)[0]
    assert report["report_data"] == {"direct": ["a.py"], "indirect": []}


def test_foreign_key_violation_rolls_back_whole_transaction(conn):
    with pytest.raises(DatabaseError):
        with transaction(conn):
            models.add_project(conn, "p", "h", 1, 0)
            models.add_analysis(conn, 999, 0, 0, 50)    # no such project
    assert conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 0


def test_check_constraint_rejects_invalid_score(conn):
    pid = make_project(conn)
    with pytest.raises(DatabaseError):
        with transaction(conn):
            models.add_analysis(conn, pid, 0, 0, 150.0)


def test_delete_project_cascades(conn):
    pid = make_project(conn)
    with transaction(conn):
        aid = models.add_analysis(conn, pid, 1, 0, 90.0)
        models.add_impact_report(conn, aid, "b.py", 1, 50.0, {})
    with transaction(conn):
        models.delete_project(conn, pid)
    for table in ("project_files", "dependencies", "analysis_history", "impact_reports"):
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def test_sql_injection_text_is_stored_literally(conn):
    evil = "x'); DROP TABLE projects;--"
    with transaction(conn):
        models.add_project(conn, evil, "evil", 0, 0)
    names = [r["project_name"] for r in conn.execute("SELECT project_name FROM projects")]
    assert names == [evil]
