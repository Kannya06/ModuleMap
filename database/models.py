"""Reusable, parameterised CRUD helpers for the CodeScope tables."""
import json
import sqlite3
from typing import Any


def add_project(conn: sqlite3.Connection, name: str, project_hash: str,
                total_files: int, total_dependencies: int) -> tuple[int, bool]:
    """Insert a project. Returns (project_id, created); duplicates reuse the row."""
    row = conn.execute("SELECT project_id FROM projects WHERE project_hash = ?",
                       (project_hash,)).fetchone()
    if row:
        return row["project_id"], False
    cur = conn.execute(
        "INSERT INTO projects (project_name, project_hash, total_files, total_dependencies) "
        "VALUES (?, ?, ?, ?)", (name, project_hash, total_files, total_dependencies))
    return cur.lastrowid, True


def add_files(conn: sqlite3.Connection, project_id: int,
              files: list[tuple[str, str, int]]) -> None:
    """files: (file_path, file_hash, file_size)."""
    conn.executemany(
        "INSERT OR IGNORE INTO project_files (project_id, file_path, file_hash, file_size) "
        "VALUES (?, ?, ?, ?)", [(project_id, *f) for f in files])


def add_dependencies(conn: sqlite3.Connection, project_id: int,
                     deps: list[tuple[str, str, str]]) -> None:
    """deps: (source_file, target_file, dependency_type)."""
    conn.executemany(
        "INSERT OR IGNORE INTO dependencies (project_id, source_file, target_file, dependency_type) "
        "VALUES (?, ?, ?, ?)", [(project_id, *d) for d in deps])


def add_analysis(conn: sqlite3.Connection, project_id: int, total_dependencies: int,
                 circular_count: int, health_score: float) -> int:
    cur = conn.execute(
        "INSERT INTO analysis_history (project_id, total_dependencies, "
        "circular_dependency_count, health_score) VALUES (?, ?, ?, ?)",
        (project_id, total_dependencies, circular_count, health_score))
    return cur.lastrowid


def add_impact_report(conn: sqlite3.Connection, analysis_id: int, selected_file: str,
                      affected_count: int, impact_percentage: float,
                      report: dict[str, Any]) -> int:
    cur = conn.execute(
        "INSERT INTO impact_reports (analysis_id, selected_file, affected_file_count, "
        "impact_percentage, report_data) VALUES (?, ?, ?, ?, ?)",
        (analysis_id, selected_file, affected_count, impact_percentage, json.dumps(report)))
    return cur.lastrowid


def list_history(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT a.analysis_id, p.project_id, p.project_name, a.analysis_date, "
        "a.total_dependencies, a.circular_dependency_count, a.health_score "
        "FROM analysis_history a JOIN projects p ON p.project_id = a.project_id "
        "ORDER BY a.analysis_id DESC").fetchall()


def get_project_files(conn: sqlite3.Connection, project_id: int) -> list[sqlite3.Row]:
    return conn.execute("SELECT file_path, file_hash, file_size FROM project_files "
                        "WHERE project_id = ? ORDER BY file_path", (project_id,)).fetchall()


def get_project_dependencies(conn: sqlite3.Connection, project_id: int) -> list[sqlite3.Row]:
    return conn.execute("SELECT source_file, target_file, dependency_type FROM dependencies "
                        "WHERE project_id = ? ORDER BY source_file, target_file",
                        (project_id,)).fetchall()


def list_impact_reports(conn: sqlite3.Connection, analysis_id: int) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT report_id, selected_file, affected_file_count, "
                        "impact_percentage, report_data FROM impact_reports "
                        "WHERE analysis_id = ? ORDER BY report_id", (analysis_id,)).fetchall()
    return [{**dict(r), "report_data": json.loads(r["report_data"])} for r in rows]


def delete_project(conn: sqlite3.Connection, project_id: int) -> None:
    """Cascades to files, dependencies, analyses and reports."""
    conn.execute("DELETE FROM projects WHERE project_id = ?", (project_id,))
