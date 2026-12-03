"""In-memory SQLite storage for the sample shop."""
import sqlite3

from utils.helpers import utc_timestamp

_connection = sqlite3.connect(":memory:")


def init_schema() -> None:
    _connection.execute("CREATE TABLE IF NOT EXISTS users (name TEXT PRIMARY KEY, created TEXT)")
    _connection.execute("CREATE TABLE IF NOT EXISTS payments (user TEXT, cents INTEGER, created TEXT)")


def add_user(name: str) -> None:
    _connection.execute("INSERT OR IGNORE INTO users VALUES (?, ?)", (name, utc_timestamp()))


def user_exists(name: str) -> bool:
    return _connection.execute("SELECT 1 FROM users WHERE name = ?", (name,)).fetchone() is not None


def record_payment(user: str, cents: int) -> None:
    _connection.execute("INSERT INTO payments VALUES (?, ?, ?)", (user, cents, utc_timestamp()))
