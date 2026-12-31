"""Commodity prices of every state, from the government's daily price API (data.gov.in)."""
import hashlib
import json
import statistics
import urllib.parse
import urllib.request
from datetime import datetime

from app import config, db

API_URL = "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"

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


def save(records: list[dict], is_sample: bool = False, commodity: str = "Onion") -> int:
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
        if not is_sample and rows:
            conn.execute("DELETE FROM market_prices WHERE is_sample = 1")  # never mix real and fake
        conn.executemany("INSERT INTO market_prices VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                         "ON CONFLICT(commodity, market_id, price_date, variety) DO UPDATE SET "
                         "modal_price=excluded.modal_price, is_sample=excluded.is_sample", rows)
    return len(rows)


def fetch(commodity: str = "Onion") -> list[dict]:
    """Downloads all of today's records, page by page."""
    records: list[dict] = []
    for _ in range(200):
        query = urllib.parse.urlencode({
            "api-key": config.DATA_GOV_API_KEY, "format": "json", "limit": 1000,
            "offset": len(records), "filters[commodity]": commodity})
        with urllib.request.urlopen(f"{API_URL}?{query}", timeout=60) as response:
            data = json.load(response)
        page = data.get("records")
        if not isinstance(page, list):
            raise ValueError("Missing records in price feed")
        total = int(data.get("total", len(records)+len(page)))
        if not page and total > len(records):
            raise ValueError("Incomplete price feed")
        records.extend(page)
        if len(records) >= total:
            break
    else:
        raise ValueError("Price feed exceeded page limit")
    return records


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
