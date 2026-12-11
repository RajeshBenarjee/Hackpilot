"""Print a bcrypt hash for ADMIN_PASSWORD_HASH or the Users tab's password_hash column.

    uv run python scripts/hash_password.py            make a hash (type the password twice)
    uv run python scripts/hash_password.py --check    test a password against ADMIN_PASSWORD_HASH

The password is read without echo and never printed or logged.
"""

import argparse
import getpass
import sys
from collections.abc import Sequence

from hackpilot.core.auth import hash_password
from hackpilot.core.auth.passwords import verify_password
from hackpilot.core.config import load_core_settings


def check() -> int:
    settings = load_core_settings()
    if settings.admin_password_hash is None or not settings.admin_email:
        print("ADMIN_EMAIL / ADMIN_PASSWORD_HASH are not set in .env.", file=sys.stderr)
        return 1
    if verify_password(
        getpass.getpass("Password: "), settings.admin_password_hash.get_secret_value()
    ):
        print(f"Matches. Sign in as {settings.admin_email.strip().lower()} with this password.")
        return 0
    print(
        "Does not match ADMIN_PASSWORD_HASH. Make a new hash (run without --check),",
        file=sys.stderr,
    )
    print("paste it into .env, then restart the API.", file=sys.stderr)
    return 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scripts/hash_password.py", description=__doc__)
    parser.add_argument("--check", action="store_true", help="test against ADMIN_PASSWORD_HASH")
    if parser.parse_args(argv).check:
        return check()
    password = getpass.getpass("Password: ")
    if len(password) < 10:
        print("Use at least 10 characters.", file=sys.stderr)
        return 1
    if getpass.getpass("Again: ") != password:
        print("The passwords differ.", file=sys.stderr)
        return 1
    print(hash_password(password, load_core_settings().bcrypt_rounds))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
