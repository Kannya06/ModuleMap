"""Payment processing."""
import authentication
import database
from utils.helpers import format_price


def charge(user: str, cents: int) -> str:
    if not authentication.is_authenticated(user):
        raise PermissionError(f"{user} is not registered")
    database.record_payment(user, cents)
    return f"Charged {user} {format_price(cents)}"
