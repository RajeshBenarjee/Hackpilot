"""Print a bcrypt hash for ADMIN_PASSWORD_HASH or the Users tab's password_hash column.

    uv run python scripts/hash_password.py

The password is read without echo and never printed or logged.
"""

import getpass
import sys

from hackpilot.core.auth import hash_password
from hackpilot.core.config import load_core_settings


def main() -> int:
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
