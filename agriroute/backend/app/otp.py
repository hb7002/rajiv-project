"""Email verification for signup using Brevo's transactional API."""
import hashlib
import hmac
import logging
import secrets
import time

import httpx
from fastapi import HTTPException

from app import config, db

log = logging.getLogger("uvicorn.error")
LIFETIME = 300      # seconds a code stays valid
RESEND_AFTER = 60   # seconds between two codes
MAX_PER_HOUR = 5
MAX_ATTEMPTS = 5


def _hash(phone: str, email: str, code: str) -> str:
    # The email is included, so a code mailed to one address cannot register another
    return hashlib.sha256(f"{phone}:{email.lower()}:{code}".encode()).hexdigest()


def _deliver(email: str, code: str) -> None:
    if config.OTP_MODE == "test":
        return
    if config.OTP_MODE == "console":
        log.warning("Development OTP: %s", code)
        return
    response = httpx.post(
        "https://api.brevo.com/v3/smtp/email",
        headers={"api-key": config.BREVO_API_KEY, "accept": "application/json"},
        json={
            "sender": {"name": "AgriRoute", "email": config.BREVO_SENDER_EMAIL},
            "to": [{"email": email}],
            "subject": "Your AgriRoute signup code",
            "textContent": f"Your AgriRoute code is {code}. It expires in 5 minutes. Do not share it.",
        },
        timeout=10,
    )
    response.raise_for_status()


def send(phone: str, email: str) -> str:
    email = email.lower()
    if config.OTP_MODE == "email" and not email:
        raise HTTPException(422, "Email is required to receive the OTP")
    if config.OTP_MODE == "email" and not (config.BREVO_API_KEY and config.BREVO_SENDER_EMAIL):
        raise HTTPException(503, "Email OTP unavailable. Configure BREVO_API_KEY and BREVO_SENDER_EMAIL.")
    now = int(time.time())
    code = f"{secrets.randbelow(1_000_000):06d}"
    with db.connect() as conn:
        db.serialize(conn, "otps")  # two requests at once cannot both pass
        row = conn.execute("SELECT * FROM otps WHERE phone = ?", (phone,)).fetchone()
        if email and conn.execute(
                "SELECT 1 FROM otps WHERE email = ? AND phone != ? AND last_sent > ?",
                (email, phone, now - RESEND_AFTER)).fetchone():
            raise HTTPException(429, "Wait one minute before asking for another OTP")
        count, start = 0, now
        if row:
            if now - row["last_sent"] < RESEND_AFTER:
                raise HTTPException(429, "Wait one minute before asking for another OTP")
            if now - row["window_start"] < 3600:
                count, start = row["sent_count"], row["window_start"]
        if count >= MAX_PER_HOUR:
            raise HTTPException(429, "Too many OTPs for this number. Try after an hour.")
        conn.execute("INSERT INTO otps VALUES (?, ?, ?, 0, ?, ?, ?, ?) "
                     "ON CONFLICT(phone) DO UPDATE SET code_hash=excluded.code_hash, "
                     "expires_at=excluded.expires_at, attempts=0, sent_count=excluded.sent_count, "
                     "window_start=excluded.window_start, last_sent=excluded.last_sent, email=excluded.email",
                     (phone, _hash(phone, email, code), now + LIFETIME, count + 1, start, now, email))
    try:
        _deliver(email, code)
    except httpx.HTTPError as exc:
        # Never expose the provider payload, address, API key or code in logs.
        status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else type(exc).__name__
        log.error("Brevo delivery failed (%s)", status)
        with db.connect() as conn:
            conn.execute("UPDATE otps SET expires_at=0 WHERE phone=? AND code_hash=?",
                         (phone, _hash(phone, email, code)))
        raise HTTPException(502, "Could not send the email. Try again in a minute.") from None
    return code


def verify(phone: str, email: str, code: str) -> None:
    with db.connect() as conn:
        # Count the attempt first, so guesses are limited even when they are wrong
        cur = conn.execute(
            "UPDATE otps SET attempts = attempts + 1 "
            "WHERE phone = ? AND attempts < ? AND expires_at > ?",
            (phone, MAX_ATTEMPTS, int(time.time())))
        row = conn.execute("SELECT code_hash FROM otps WHERE phone = ?", (phone,)).fetchone()
    if cur.rowcount == 0 or not hmac.compare_digest(row["code_hash"], _hash(phone, email, code)):
        raise HTTPException(400, "Wrong or expired OTP")
