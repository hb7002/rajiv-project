from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field

from app import config
from app.schemas import Strict
from app.services import intelligence, markets
from app.services.advisor import advice
from app.services.forecaster import predict

router = APIRouter(prefix="/insights", tags=["Mandi intelligence"])
MarketId = Annotated[str, Field(pattern=r"^[0-9a-f]{12}$")]


@router.get("/crops")
def crops():
    return markets.CROPS


@router.get("/history")
def history(commodity: str, market_id: MarketId, days: int = Query(30, ge=1, le=1096)):
    cutoff = config.today() - timedelta(days=days)
    return [{"date": d, "price_per_kg": p} for d, p in intelligence.history(commodity, market_id)
            if d >= cutoff]


@router.get("/forecast")
def forecast(commodity: str, market_id: MarketId, horizon: Literal["7", "14"] = "7"):
    series = intelligence.history(commodity, market_id)
    result = predict(series, config.today(), int(horizon))
    if not result:
        raise HTTPException(422, "Insufficient recent history for this market and crop")
    return {"commodity": commodity, "market_id": market_id, "horizon_days": int(horizon),
            "price_date": series[-1][0], "as_of": config.today(), **result}


@router.get("/plan")
def plan(commodity: str, state: str, district: str, maturity_days: int = Query(ge=1, le=730)):
    result = intelligence.season(commodity, state, district, maturity_days)
    if not result:
        raise HTTPException(422, "Need two comparable months across three complete calendar years")
    return result


class Trip(Strict):
    km: float = Field(ge=0, le=2000)
    hours: float = Field(ge=0, le=240)
    transport_rs: float = Field(ge=0, le=1e7)
    fees_rs: float = Field(default=0, ge=0, le=1e7)


class Decision(Strict):
    commodity: str
    state: str
    quantity_kg: float = Field(gt=0, le=100000)
    trips: dict[MarketId, Trip] = Field(min_length=1, max_length=50)
    time_value_per_hour: float = Field(ge=0, le=10000)
    storage_loss_7d: float = Field(ge=0, le=1)
    storage_rs_7d: float = Field(ge=0, le=1e7)
    trader_offer_per_kg: float | None = Field(default=None, gt=0, le=10000)


@router.post("/decision")
def decision(body: Decision):
    """Compare whole-load costs. Trader offer assumes collection at the farm."""
    known = {m["market_id"]: m for m in markets.in_state(body.state, body.commodity)}
    results = []
    qty = body.quantity_kg
    for key, trip in body.trips.items():
        if key not in known:
            raise HTTPException(404, "Unknown market for crop and state")
        m = known[key]
        if m["stale"]:
            continue
        cost = trip.transport_rs + trip.fees_rs + trip.hours * body.time_value_per_hour
        week = predict(intelligence.history(body.commodity, key), config.today(), 7)
        if week:
            week = {k: round(p*qty*(1-body.storage_loss_7d)-cost-body.storage_rs_7d, 2)
                    for k, p in week.items()}
        results.append({**m, "km": trip.km, "hours": trip.hours, "cost_rs": round(cost, 2),
                        "net_rs": round(qty*m["price_per_kg"]-cost, 2), "week_net_rs": week})
    if not results:
        raise HTTPException(422, "No recent prices")
    results.sort(key=lambda m: -m["net_rs"])
    best = results[0]
    alternative = max((m for m in results if m["week_net_rs"]),
                      key=lambda m: m["week_net_rs"]["expected"], default=None)
    offer = body.trader_offer_per_kg
    now = max(best["net_rs"], (offer or 0)*qty)
    action = "not_sure"
    if alternative:
        week = alternative["week_net_rs"]
        action = advice(now, week["expected"], week["low"])
    if now <= 0 and action != "wait":
        action = "avoid_trip"
    target = alternative if action == "wait" else best
    local = offer is not None and offer*qty >= best["net_rs"]
    nearest = min(results, key=lambda m: m["km"])
    out = {"results": results, "advice": action,
           "destination": None if (local and action != "wait") or action == "avoid_trip" else target["market_id"],
           "best_now": "trader" if local else best["market_id"] if best["net_rs"] > 0 else None,
           "vs_nearest": {"market_id": nearest["market_id"],
                          "price_gap_per_kg": round(best["price_per_kg"]-nearest["price_per_kg"], 2),
                          "net_gain_rs": round(best["net_rs"]-nearest["net_rs"], 2)}}
    if offer is not None:
        floor = round(max(0., best["net_rs"]/qty), 2)
        price = best["price_per_kg"]
        out["bargain"] = {"indicative_range_per_kg": [floor, price],
                          "offer_gain_vs_trip_rs": round(offer*qty-best["net_rs"], 2),
                          "talking_points": [f"{best['market']} quoted Rs {price}/kg on {best['price_date']}.",
                                             f"After costs I keep Rs {floor}/kg. Can you match or improve it?",
                                             "Confirm grade, deductions, pickup and payment date."]}
    return out
