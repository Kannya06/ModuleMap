PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS projects (
    project_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    project_name       TEXT    NOT NULL,
    project_hash       TEXT    NOT NULL UNIQUE,
    upload_date        TEXT    NOT NULL DEFAULT (datetime('now')),
    total_files        INTEGER NOT NULL CHECK (total_files >= 0),
    total_dependencies INTEGER NOT NULL CHECK (total_dependencies >= 0)
);

CREATE TABLE IF NOT EXISTS project_files (
    file_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    file_path  TEXT    NOT NULL,
    file_hash  TEXT    NOT NULL,
    file_size  INTEGER NOT NULL CHECK (file_size >= 0),
    UNIQUE (project_id, file_path)
);

CREATE TABLE IF NOT EXISTS dependencies (
    dependency_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    source_file     TEXT    NOT NULL,
    target_file     TEXT    NOT NULL,
    dependency_type TEXT    NOT NULL CHECK (dependency_type IN ('import', 'from', 'relative')),
    UNIQUE (project_id, source_file, target_file)
);

CREATE TABLE IF NOT EXISTS analysis_history (
    analysis_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id                INTEGER NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    analysis_date             TEXT    NOT NULL DEFAULT (datetime('now')),
    total_dependencies        INTEGER NOT NULL CHECK (total_dependencies >= 0),
    circular_dependency_count INTEGER NOT NULL CHECK (circular_dependency_count >= 0),
    health_score              REAL    NOT NULL CHECK (health_score BETWEEN 0 AND 100)
);

CREATE TABLE IF NOT EXISTS impact_reports (
    report_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id         INTEGER NOT NULL REFERENCES analysis_history(analysis_id) ON DELETE CASCADE,
    selected_file       TEXT    NOT NULL,
    affected_file_count INTEGER NOT NULL CHECK (affected_file_count >= 0),
    impact_percentage   REAL    NOT NULL CHECK (impact_percentage BETWEEN 0 AND 100),
    report_data         TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_files_project    ON project_files(project_id);
CREATE INDEX IF NOT EXISTS idx_deps_project     ON dependencies(project_id);
CREATE INDEX IF NOT EXISTS idx_deps_target      ON dependencies(project_id, target_file);
CREATE INDEX IF NOT EXISTS idx_analysis_project ON analysis_history(project_id);
CREATE INDEX IF NOT EXISTS idx_reports_analysis ON impact_reports(analysis_id);
