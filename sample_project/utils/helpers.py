"""Small helper functions used across the sample project."""
from datetime import datetime, timezone


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def format_price(cents: int) -> str:
    return f"${cents / 100:,.2f}"
