"""All mandis of a state, and the best one for the farmer's transport cost."""
from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth import current_farmer

from app.schemas import BestMandi
from app.services import distance, markets

router = APIRouter()


@router.get("/states")
def states():
    return markets.STATES


@router.get("/market-states")
def market_states(commodity: str = "Onion"):
    return markets.states_with_data(commodity)


@router.get("/state-mandis")
def state_mandis(commodity: str = "Onion", state: str = Query(min_length=2, max_length=60)):
    return markets.in_state(state, commodity)


@router.post("/best-mandi")
def best_mandi(body: BestMandi):
    known = {m["market_id"]: m for m in markets.in_state(body.state, body.commodity)}
    if any(key not in known for key in body.costs):
        raise HTTPException(404, "Unknown mandi for this state")
    results = []
    for key, rate in body.costs.items():
        m = known[key]
        sale = body.quantity_kg * m["price_per_kg"]
        transport = body.quantity_kg / 100 * rate
        results.append({**m, "sale_amount": round(sale, 2), "transport_cost": round(transport, 2),
                        "net_amount": round(sale - transport, 2)})
    results.sort(key=lambda r: (r["stale"], -r["net_amount"]))  # old prices go last

    fresh = [r for r in results if not r["stale"]]
    best = fresh[0] if fresh else None
    if best is None:
        message = "No recent price for these mandis, so no recommendation."
    elif best["net_amount"] <= 0:
        message = "Transport costs as much as the sale or more in every mandi entered."
    else:
        message = f"Best: {best['market']}. You keep about Rs {best['net_amount']} after transport."
        if len(fresh) > 1:
            message += f" That is Rs {round(best['net_amount'] - fresh[1]['net_amount'], 2)} more than the next one."
        message += " Commission and loading charges are not subtracted."
    return {"best": best, "message": message, "results": results}


@router.get("/mandi-distances")
def mandi_distances(state: str = Query(min_length=2, max_length=60),
                    commodity: str = "Onion", farmer: dict = Depends(current_farmer)):
    """Road distance from the logged-in farmer's address to each mandi of a state."""
    return distance.to_mandis(farmer, markets.in_state(state, commodity), state)
