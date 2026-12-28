"""Password hashing and login sessions."""
import hashlib
import hmac
import secrets
import time

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import config, db

bearer = HTTPBearer(auto_error=False)


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5)


def hash_password(password: str) -> str:
    """Only a salted hash is stored, never the password."""
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{_scrypt(password, salt).hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = stored.split(":")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)).hex(), digest)


# Used when the phone number is unknown, so both cases take the same time
DUMMY_HASH = hash_password(secrets.token_hex(16))


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(conn, farmer_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
    conn.execute("INSERT INTO sessions VALUES (?, ?, ?)",
                 (_hash_token(token), farmer_id, now + config.SESSION_DAYS * 86400))
    return token


def current_farmer(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> dict:
    """Routes that depend on this need a valid login."""
    if creds:
        with db.connect() as conn:
            row = conn.execute(
                "SELECT f.id, f.name, f.phone, f.state, f.district, f.address, f.pincode, f.email FROM sessions s "
                "JOIN farmers f ON f.id = s.farmer_id "
                "WHERE s.token_hash = ? AND s.expires_at > ?",
                (_hash_token(creds.credentials), int(time.time()))).fetchone()
        if row:
            return {**dict(row), "token_hash": _hash_token(creds.credentials)}
    raise HTTPException(401, "Please log in")
