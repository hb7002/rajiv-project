"""Daily prices from the India API Agmarknet mirror."""
import hashlib
import statistics
import time
import urllib.parse
from collections import defaultdict
from datetime import datetime, timedelta

import httpx

from app import config, db

STATES = [
    "Andaman and Nicobar", "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chandigarh",
    "Chhattisgarh", "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Goa", "Gujarat",
    "Haryana", "Himachal Pradesh", "Jammu and Kashmir", "Jharkhand", "Karnataka", "Kerala",
    "Ladakh", "Lakshadweep", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram",
    "Nagaland", "Odisha", "Puducherry", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu",
    "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
]
# Other spellings that may appear in the government data
ALIASES = {"nct of delhi": "Delhi", "chattisgarh": "Chhattisgarh", "uttrakhand": "Uttarakhand",
           "orissa": "Odisha", "pondicherry": "Puducherry", "keralam": "Kerala"}


def state_name(raw: str) -> str:
    key = raw.strip().lower()
    return ALIASES.get(key) or next((s for s in STATES if s.lower() == key), raw.strip())


def market_id(state: str, district: str, market: str) -> str:
    return hashlib.sha256(f"{state}|{district}|{market}".lower().encode()).hexdigest()[:12]


CROPS = ("Onion", "Tomato", "Potato", "Wheat", "Maize", "Rice", "Arhar (Tur/Red Gram)(Whole)")


def save(records: list[dict], is_sample: bool = False, commodity: str = "Onion", *, fill_only=False) -> int:
    """Stores API records. Prices arrive in Rs per quintal and are kept in Rs per kg."""
    rows = []
    for r in records:
        try:
            crop = (r.get("commodity") or commodity).strip()
            crop = next((c for c in CROPS if c.lower() == crop.lower()), None)
            if not crop:
                continue
            state = state_name(r["state"])
            district, market = r["district"].strip(), r["market"].strip()
            day = datetime.strptime(r["arrival_date"], "%d/%m/%Y").date()
            price = float(r["modal_price"]) / 100
        except (KeyError, ValueError, TypeError, AttributeError):
            continue  # skip broken rows
        if not (state and market and 0 < price <= 1000 and day <= config.today()):
            continue
        rows.append((crop, market_id(state, district, market), state, district, market, day.isoformat(),
                     f"{r.get('variety', '')}|{r.get('grade', '')}", price, int(is_sample)))
    with db.connect() as conn:
        db.serialize(conn, "market_prices")
        if is_sample and conn.execute("SELECT 1 FROM market_prices WHERE is_sample=0 LIMIT 1").fetchone():
            raise ValueError("Use a separate DB_PATH for sample data")
        if fill_only and conn.execute("SELECT 1 FROM market_prices WHERE is_sample=1 LIMIT 1").fetchone():
            raise ValueError("Use an empty or real-price database for mirror imports")
        if not is_sample and rows:
            conn.execute("DELETE FROM market_prices WHERE is_sample = 1")  # never mix real and fake
        if fill_only:
            conn.executemany("INSERT INTO market_prices VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                             "ON CONFLICT DO NOTHING", rows)
            return len(rows)
        conn.executemany("INSERT INTO market_prices VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                         "ON CONFLICT(commodity, market_id, price_date, variety) DO UPDATE SET "
                         "modal_price=excluded.modal_price, is_sample=excluded.is_sample", rows)
    return len(rows)


def prune_prices(crop):
    """Only retire raw prices after a fresh import. Archive each month before its first deletion."""
    today = config.today()
    if config.PRICE_RETENTION_DAYS < 14:
        raise ValueError("Keep at least 14 days")
    cutoff = (today - timedelta(days=config.PRICE_RETENTION_DAYS - 1)).isoformat()
    oldest = f"{today.year-3}-01"
    with db.connect() as conn:
        db.serialize(conn, "market_prices")
        latest = conn.execute("SELECT MAX(price_date) FROM market_prices WHERE commodity=? AND is_sample=0",
                              (crop,)).fetchone()[0]
        if not latest or latest < (today-timedelta(days=config.STALE_DAYS)).isoformat():
            return 0
        months = conn.execute("SELECT DISTINCT substr(price_date,1,7) FROM market_prices "
                              "WHERE commodity=? AND price_date<? AND is_sample=0", (crop, cutoff)).fetchall()
        for (month,) in months:
            if month < oldest:
                continue
            daily = defaultdict(list)
            for state, district, day, market, price in conn.execute(
                    "SELECT state, LOWER(district), price_date, market_id, modal_price FROM market_prices "
                    "WHERE commodity=? AND price_date BETWEEN ? AND ? AND is_sample=0",
                    (crop, month+"-01", month+"-31")):
                daily[state, district, day, market].append(price)
            groups = defaultdict(list)
            for (state, district, _, _), prices in daily.items():
                groups[state, district].append(statistics.median(prices))
            conn.executemany("INSERT INTO district_months VALUES (?,?,?,?,?,?) "
                             "ON CONFLICT(commodity,state,district,month_key) DO UPDATE SET "
                             "observations=excluded.observations, median_price=excluded.median_price "
                             "WHERE excluded.observations>district_months.observations",
                             [(crop, s, d, month, statistics.median(v), len(v)) for (s,d),v in groups.items()])
        conn.execute("DELETE FROM district_months WHERE commodity=? AND month_key<?", (crop, oldest))
        return conn.execute("DELETE FROM market_prices WHERE commodity=? AND is_sample=0 AND price_date<?",
                            (crop, cutoff)).rowcount


def states_with_data(commodity="Onion") -> list[str]:
    with db.connect() as conn:
        rows = conn.execute("SELECT DISTINCT state FROM market_prices WHERE commodity=? ORDER BY state", (commodity,))
        return [r["state"] for r in rows]


def in_state(state: str, commodity="Onion") -> list[dict]:
    """Every mandi seen in this state, with its latest price."""
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT p.* FROM market_prices p JOIN (SELECT market_id, MAX(price_date) AS day "
            "FROM market_prices WHERE state = ? AND commodity = ? GROUP BY market_id) latest "
            "ON p.market_id = latest.market_id AND p.price_date = latest.day WHERE p.commodity = ?",
            (state, commodity, commodity)).fetchall()
    grouped: dict = {}
    for r in rows:
        grouped.setdefault(r["market_id"], []).append(r)
    result = []
    for key, items in grouped.items():
        first = items[0]
        day = datetime.strptime(first["price_date"], "%Y-%m-%d").date()
        result.append({
            "market_id": key, "market": first["market"], "district": first["district"],
            "price_per_kg": round(statistics.median(i["modal_price"] for i in items), 2),
            "price_date": first["price_date"],
            "stale": (config.today() - day).days > config.STALE_DAYS,
            "is_sample": bool(first["is_sample"]),
        })
    return sorted(result, key=lambda m: (m["district"], m["market"]))

def fetch_mirror(commodity, timeout=20):
    """Public India API. Retry transient failures without sending credentials."""
    query = urllib.parse.urlencode({"commodity": commodity, "limit": 1000})
    for attempt in range(3):
        try:
            response = httpx.get("https://api.dharun.dev/v1/mandi?" + query, timeout=timeout)
            response.raise_for_status()
            break
        except httpx.HTTPStatusError as exc:
            if attempt == 2 or exc.response.status_code < 500:
                raise
        except httpx.TransportError:
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)
    rows = response.json()["data"]
    if not isinstance(rows, list):
        raise ValueError("Invalid mirror response")
    if len(rows) == 1000:
        print("Mirror page limit reached. Coverage may be partial.")
    records = []
    for row in rows:
        if row.get("commodity", "").casefold() != commodity.casefold():
            continue
        day = datetime.strptime(row["date"], "%Y-%m-%d")
        records.append({**row, "arrival_date": day.strftime("%d/%m/%Y")})
    return records
