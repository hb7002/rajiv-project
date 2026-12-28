"""Ranks mandis and decides: wait, sell now, or not sure."""
from app import config
from app.services import data_loader
from app.services.forecaster import forecast
from app.services.revenue import net_revenue


def advice(today_net, week_expected, week_low) -> str:
    if week_low > today_net:
        return "wait"
    if week_expected <= today_net:
        return "sell_now"
    return "not_sure"


def recommend(village_id: str, qty_kg: float, vehicle_type: str, as_of) -> dict:
    vehicle = data_loader.vehicles()[vehicle_type]
    results, warnings = [], []

    for mandi_id, name in data_loader.mandis().items():
        km = data_loader.distances().get((village_id, mandi_id))
        charges = data_loader.charges().get(mandi_id)
        h = data_loader.history(mandi_id, as_of)
        if km is None or charges is None or h.empty:
            warnings.append(f"{name}: left out because data is missing")
            continue

        last = h.iloc[-1]
        price = float(last["modal_price"])
        stale = (as_of - last["date"]).days > config.STALE_DAYS
        week = None
        if stale:
            warnings.append(f"{name}: last price is from {last['date']}, no sell/wait advice")
        else:
            f = forecast(mandi_id, as_of, 7)
            if f:
                week = {
                    key: net_revenue(qty_kg, f[key], km, vehicle, charges, config.STORAGE_LOSS_7D)
                    for key in ("expected", "low", "high")
                }
        results.append({
            "mandi_id": mandi_id,
            "name": name,
            "distance_km": km,
            "price_date": last["date"],
            "stale": stale,
            "today": {
                "price_per_kg": price,
                "net_revenue": net_revenue(qty_kg, price, km, vehicle, charges),
            },
            "week": week,
        })

    # Fresh mandis first, then highest money today
    results.sort(key=lambda r: (r["stale"], -r["today"]["net_revenue"]))
    fresh = [r for r in results if not r["stale"]]
    decision, target, close_call = "no_recent_data", None, False

    if fresh:
        best_today = fresh[0]
        with_week = [r for r in fresh if r["week"]]
        if with_week:
            best_week = max(with_week, key=lambda r: r["week"]["expected"])
            decision = advice(
                best_today["today"]["net_revenue"],
                best_week["week"]["expected"],
                best_week["week"]["low"],
            )
            target = (best_week if decision == "wait" else best_today)["mandi_id"]
        else:
            decision, target = "not_sure", best_today["mandi_id"]

        # Close call: second mandi is within the first one's uncertainty
        if len(fresh) > 1 and best_today["week"]:
            margin = best_today["week"]["expected"] - best_today["week"]["low"]
            gap = best_today["today"]["net_revenue"] - fresh[1]["today"]["net_revenue"]
            close_call = gap <= margin

    return {
        "as_of": as_of,
        "advice": decision,
        "advice_mandi_id": target,
        "close_call": close_call,
        "warnings": warnings,
        "mandis": results,
    }
