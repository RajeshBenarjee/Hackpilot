"""bcrypt password hashes.

bcrypt reads at most 72 bytes, and bcrypt 5 refuses longer input. Every password is
therefore first reduced to a fixed 44-byte SHA-256 digest (base64), so long
passphrases keep all their entropy. Make hashes with ``scripts/hash_password.py``.
"""

import base64
import hashlib

import bcrypt


def _prepared(password: str) -> bytes:
    return base64.b64encode(hashlib.sha256(password.encode("utf-8")).digest())


def hash_password(password: str, rounds: int = 12) -> str:
    return bcrypt.hashpw(_prepared(password), bcrypt.gensalt(rounds)).decode("ascii")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(_prepared(password), hashed.encode("ascii"))
    except (ValueError, UnicodeEncodeError):  # not a bcrypt hash
        return False
