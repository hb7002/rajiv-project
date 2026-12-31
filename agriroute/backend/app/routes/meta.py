from fastapi import APIRouter

from app import config, db
from app.services import data_loader

router = APIRouter()


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/ready")
def ready():
    """Check storage and disclose only feature availability."""
    with db.connect() as conn:
        conn.execute("SELECT 1 FROM farmers LIMIT 1")
    return {"database": "postgresql" if config.DATABASE_URL else "sqlite",
            "email_ready": bool(config.OTP_MODE == "email" and config.BREVO_API_KEY and config.BREVO_SENDER_EMAIL),
            "routing": bool(config.ORS_API_KEY), "voice": bool(config.SARVAM_API_KEY)}


@router.get("/market-catalog")
def catalog():
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT commodity, state, COUNT(DISTINCT market_id) AS markets, MAX(price_date) AS latest, "
            "MAX(is_sample) AS sample FROM market_prices GROUP BY commodity,state ORDER BY commodity,state")
        return [dict(row) for row in rows]


@router.get("/villages")
def villages():
    return [{"village_id": k, "name": v} for k, v in data_loader.villages().items()]


@router.get("/vehicles")
def vehicles():
    return list(data_loader.vehicles().values())


@router.get("/mandis")
def mandis():
    p = data_loader.prices()
    latest = p.groupby("mandi_id")["date"].max().to_dict()
    return [
        {"mandi_id": k, "name": v, "latest_price_date": latest.get(k)}
        for k, v in data_loader.mandis().items()
    ]
