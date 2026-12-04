import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt

from app.config import SECRET_KEY, TOKEN_MINUTES


def hash_password(password: str) -> str:
    """Salted scrypt hash. We never store the real password."""
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt_hex, digest_hex = stored.split(":")
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1)
    return hmac.compare_digest(digest.hex(), digest_hex)


def create_token(user_id: int) -> str:
    expires = datetime.now(timezone.utc) + timedelta(minutes=TOKEN_MINUTES)
    return jwt.encode({"sub": str(user_id), "exp": expires}, SECRET_KEY, algorithm="HS256")


def read_token(token: str) -> int:
    return int(jwt.decode(token, SECRET_KEY, algorithms=["HS256"])["sub"])
