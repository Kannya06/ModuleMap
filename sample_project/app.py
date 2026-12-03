"""Entry point of the sample shop application."""
import authentication
import database
import payment
from utils import helpers


def main() -> None:
    database.init_schema()
    print(authentication.register("alice"))
    print(payment.charge("alice", 1999))
    print("Price check:", helpers.format_price(1999))


if __name__ == "__main__":
    main()
