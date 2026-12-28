from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError


hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return hasher.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    try:
        return hasher.verify(encoded, password)
    except (InvalidHashError, VerificationError, UnicodeEncodeError):
        return False
