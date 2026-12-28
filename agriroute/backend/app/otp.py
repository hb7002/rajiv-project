"""One-time codes sent to the farmer's phone during signup."""
import base64
import hashlib
import hmac
import json
import logging
import secrets
import subprocess
import time
import urllib.parse
import urllib.request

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


def _deliver(phone: str, email: str, code: str) -> None:
    if config.OTP_MODE == "email":
        # Runs mailer/send.js (nodemailer). Data goes through stdin, never the command line.
        subprocess.run(["node", str(config.BASE_DIR / "mailer" / "send.js")],
                       input=json.dumps({"to": email, "code": code}), text=True,
                       capture_output=True, timeout=20, check=True)
        return
    if config.OTP_MODE != "twilio":
        log.warning("OTP for %s is %s", phone, code)
        return
    data = urllib.parse.urlencode({
        "To": f"+91{phone}", "From": config.TWILIO_FROM,
        "Body": f"Your AgriRoute code is {code}. It works for 5 minutes."}).encode()
    request = urllib.request.Request(
        f"https://api.twilio.com/2010-04-01/Accounts/{config.TWILIO_SID}/Messages.json", data=data)
    basic = base64.b64encode(f"{config.TWILIO_SID}:{config.TWILIO_TOKEN}".encode()).decode()
    request.add_header("Authorization", "Basic " + basic)
    urllib.request.urlopen(request, timeout=10).close()


def send(phone: str, email: str) -> str:
    email = email.lower()
    if config.OTP_MODE == "email" and not email:
        raise HTTPException(422, "Email is required to receive the OTP")
    now = int(time.time())
    code = f"{secrets.randbelow(1_000_000):06d}"
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")  # two requests at once cannot both pass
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
        conn.execute("INSERT OR REPLACE INTO otps VALUES (?, ?, ?, 0, ?, ?, ?, ?)",
                     (phone, _hash(phone, email, code), now + LIFETIME, count + 1, start, now, email))
    try:
        _deliver(phone, email, code)
    except (OSError, subprocess.SubprocessError) as e:
        log.error("OTP sending failed: %s", getattr(e, "stderr", None) or type(e).__name__)
        raise HTTPException(502, "Could not send the OTP. Try again in a minute.")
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
