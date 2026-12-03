"""SQLite connection handling and schema initialisation."""
import contextlib
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import config

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


class DatabaseError(Exception):
    """Raised for any database failure, with a user-safe message."""


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: Path | str | None = None) -> None:
    """Create all tables and indexes if they do not exist yet."""
    try:
        with contextlib.closing(get_connection(db_path)) as conn:
            conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    except (sqlite3.Error, OSError) as exc:
        raise DatabaseError("Could not initialise the database.") from exc


@contextlib.contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Commit on success, roll back on failure."""
    try:
        yield conn
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise DatabaseError("A database operation failed.") from exc
    except Exception:
        conn.rollback()
        raise
