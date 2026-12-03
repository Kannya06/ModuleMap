"""User registration and login checks."""
import database
from utils.helpers import utc_timestamp


def register(name: str) -> str:
    database.add_user(name)
    return f"{name} registered at {utc_timestamp()}"


def is_authenticated(name: str) -> bool:
    return database.user_exists(name)
