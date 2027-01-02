"""Market observations and seasonal summaries in rupees per kilogram."""
from collections import defaultdict
from datetime import date, timedelta
from statistics import median

from app import config, db


def history(crop, market_id):
    today = config.today()
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT price_date, modal_price FROM market_prices WHERE commodity=? "
            "AND market_id=? AND price_date BETWEEN ? AND ? ORDER BY price_date",
            (crop, market_id, (today - timedelta(days=1096)).isoformat(), today.isoformat()))
        daily = defaultdict(list)
        for row in rows:
            daily[date.fromisoformat(row[0])].append(row[1])
    return [(day, median(prices)) for day, prices in daily.items()]


def season(crop, state, district, maturity_days):
    year = config.today().year
    years = list(range(year-3, year))
    daily = defaultdict(list)
    with db.connect() as conn:
        summaries = {r[0]: (r[1], r[2]) for r in conn.execute(
            "SELECT month_key, median_price, observations FROM district_months "
            "WHERE commodity=? AND state=? AND district=LOWER(?)", (crop, state, district))}
        for day, market, price in conn.execute(
                "SELECT price_date, market_id, modal_price FROM market_prices "
                "WHERE commodity=? AND state=? AND LOWER(district)=LOWER(?) "
                "AND price_date>=? AND price_date<?",
                (crop, state, district, f"{year-3}-01-01", f"{year}-01-01")):
            daily[day, market].append(price)
    months = defaultdict(list)
    for (day, _), prices in daily.items():
        months[day[:7]].append(median(prices))
    for key, (price, count) in summaries.items():
        if count >= 3 and len(months[key]) < count:
            months[key] = [price] * 3
    scores = []
    for m in range(1, 13):
        buckets = [months[f"{y}-{m:02}"] for y in years]
        if all(len(b) >= 3 for b in buckets):
            scores.append({"month": m, "median_per_kg": round(median(map(median, buckets)), 2)})
    scores.sort(key=lambda s: -s["median_per_kg"])
    if len(scores) < 2:
        return None
    month = scores[0]["month"]
    start = date(year, month, 1) - timedelta(days=maturity_days)
    while start < config.today():
        year += 1
        start = date(year, month, 1) - timedelta(days=maturity_days)
    end = date(year + month//12, month%12+1, 1) - timedelta(days=maturity_days+1)
    return {"years": years, "harvest_months": scores, "candidate_sowing_window": [start, end],
            "warning": "Price seasonality only. Check local sowing season, variety and weather."}
