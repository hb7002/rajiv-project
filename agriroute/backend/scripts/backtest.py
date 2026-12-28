"""Compares AgriRoute with 'nearest mandi' and 'best price today'.

Each decision uses only prices known on that day. The sale happens at the
price of a LATER trading day, which was not known when deciding.

Run: python -m scripts.backtest --days 180
Use it on validation dates while choosing a model. Run the test period once, at the end.
"""
import argparse
from datetime import date, timedelta

from app import config
from app.services import advisor, data_loader
from app.services.revenue import net_revenue


def run(days=180, qty=2000, vehicle="tempo", end=None, step=7):
    end = end or data_loader.prices()["date"].max() - timedelta(days=10)
    totals = {"agriroute": 0.0, "nearest": 0.0, "best_price_today": 0.0}
    count = 0
    for village in data_loader.villages():
        day = end - timedelta(days=days)
        while day <= end:
            res = advisor.recommend(village, qty, vehicle, day)
            fresh = [m for m in res["mandis"] if not m["stale"]]
            if fresh:
                wait = res["advice"] == "wait"
                picks = {
                    "agriroute": (res["advice_mandi_id"], 7 if wait else 1),
                    "nearest": (min(fresh, key=lambda m: m["distance_km"])["mandi_id"], 1),
                    "best_price_today": (
                        max(fresh, key=lambda m: m["today"]["price_per_kg"])["mandi_id"], 1),
                }
                money = {}
                for name, (mandi, delay) in picks.items():
                    found = data_loader.price_from(mandi, day + timedelta(days=delay))
                    if found is None:
                        break
                    money[name] = net_revenue(
                        qty, found[1], data_loader.distances()[(village, mandi)],
                        data_loader.vehicles()[vehicle], data_loader.charges()[mandi],
                        config.STORAGE_LOSS_7D if delay == 7 else 0.0)
                if len(money) == len(picks):
                    count += 1
                    for name in totals:
                        totals[name] += money[name]
            day += timedelta(days=step)
    return count, {k: round(v / count, 2) if count else None for k, v in totals.items()}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=180)
    ap.add_argument("--end", type=date.fromisoformat)
    args = ap.parse_args()
    n, avg = run(days=args.days, end=args.end)
    print(f"Decisions tested: {n}")
    for name, value in avg.items():
        print(f"{name:18} average net revenue: {value}")
