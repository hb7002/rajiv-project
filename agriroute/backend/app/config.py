"""Settings. Change them with environment variables, not by editing code."""
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")  # must run before any setting is read
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DB_PATH = Path(os.getenv("DB_PATH", BASE_DIR / "agriroute.db"))
SESSION_DAYS = 7
IST = timezone(timedelta(hours=5, minutes=30))
ENV = os.getenv("ENV", "development")


def _list(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


# Websites allowed to call this API from a browser
ALLOWED_ORIGINS = _list("ALLOWED_ORIGINS", "http://localhost:5173")
# Host names this server answers to
ALLOWED_HOSTS = _list("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver")

# Render injects this hostname for same-origin static pages and API requests.
if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])

RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))
MAX_BODY_BYTES = 8000
STALE_DAYS = 3
# PLACEHOLDER: share of onion lost in 7 days of storage. Replace with a sourced value.
STORAGE_LOSS_7D = float(os.getenv("STORAGE_LOSS_7D", "0.03"))

# Signup uses Brevo HTTPS. Console and test modes are local-only.
OTP_MODE = os.getenv("OTP_MODE", "email")
BREVO_API_KEY = os.getenv("BREVO_API_KEY", "").strip()
BREVO_SENDER_EMAIL = os.getenv("BREVO_SENDER_EMAIL", "").strip()

# Free key from openrouteservice, for road distances
ORS_API_KEY = os.getenv("ORS_API_KEY", "")
TWILIO_SID = os.getenv("TWILIO_SID", "")
TWILIO_TOKEN = os.getenv("TWILIO_TOKEN", "")
TWILIO_FROM = os.getenv("TWILIO_FROM", "")

# Free key from your data.gov.in account. Never write the key in the code.
DATA_GOV_API_KEY = os.getenv("DATA_GOV_API_KEY", "")


SARVAM_API_KEY = os.getenv("SARVAM_API_KEY", "")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")


def today() -> date:
    """Today in India, even if the server runs on another time zone."""
    return datetime.now(IST).date()
