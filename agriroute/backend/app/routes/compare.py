"""Compares what the model predicted with the price that actually arrived."""
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Path, Query

from app import config
from app.schemas import ID_PATTERN
from app.services import data_loader
from app.services.forecaster import forecast

router = APIRouter()


@router.get("/compare/{mandi_id}")
def compare(
    mandi_id: str = Path(pattern=ID_PATTERN),
    horizon: Literal["1", "7"] = "7",
    days: int = Query(30, ge=1, le=90),
):
    if mandi_id not in data_loader.mandis():
        raise HTTPException(404, "Unknown mandi")
    h = int(horizon)
    history = data_loader.history(mandi_id, config.today())
    rows = []
    for made_on in list(history["date"])[-days:]:
        f = forecast(mandi_id, made_on, h)  # sees prices up to made_on only
        if f is None:
            continue
        target = made_on + timedelta(days=h)
        found = data_loader.price_from(mandi_id, target)
        actual = found[1] if found and found[0] <= config.today() else None
        rows.append({
            "made_on": made_on,
            "target_date": target,
            **f,
            "actual": actual,  # None until that day's price arrives
            "error": None if actual is None else round(actual - f["expected"], 2),
            "in_range": None if actual is None else f["low"] <= actual <= f["high"],
        })

    done = [r for r in rows if r["actual"] is not None]
    summary = {"checked": len(done), "mae": None, "mape_percent": None, "in_range_percent": None}
    if done:
        n = len(done)
        summary["mae"] = round(sum(abs(r["error"]) for r in done) / n, 2)
        summary["mape_percent"] = round(100 * sum(abs(r["error"]) / r["actual"] for r in done) / n, 2)
        summary["in_range_percent"] = round(100 * sum(r["in_range"] for r in done) / n, 1)
    return {"mandi_id": mandi_id, "horizon_days": h, "summary": summary, "rows": rows[::-1]}
