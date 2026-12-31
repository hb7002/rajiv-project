from datetime import date, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Path, Query

from app import config
from app.schemas import ID_PATTERN
from app.services import data_loader
from app.services.forecaster import forecast

router = APIRouter()


def _known(mandi_id: str) -> None:
    if mandi_id not in data_loader.mandis():
        raise HTTPException(404, "Unknown mandi")


@router.get("/prices/{mandi_id}")
def prices(mandi_id: str = Path(pattern=ID_PATTERN), days: int = Query(90, ge=1, le=730)):
    _known(mandi_id)
    h = data_loader.history(mandi_id, config.today())
    h = h[h["date"] >= config.today() - timedelta(days=days)]
    return [{"date": d, "price_per_kg": float(p)} for d, p in zip(h["date"], h["modal_price"])]


@router.get("/forecast")
def get_forecast(
    mandi_id: str = Query(pattern=ID_PATTERN),
    horizon: Literal["1", "7", "14"] = "7",
    as_of: Optional[date] = None,
):
    _known(mandi_id)
    day = as_of or config.today()
    h = data_loader.history(mandi_id, day)
    if h.empty or (day - h["date"].iloc[-1]).days > config.STALE_DAYS:
        raise HTTPException(422, "No recent price for this mandi")
    result = forecast(mandi_id, day, int(horizon))
    if result is None:
        raise HTTPException(422, "Not enough price history")
    return {"mandi_id": mandi_id, "horizon_days": int(horizon), "as_of": day, **result}
