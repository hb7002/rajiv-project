"""Road distance from the farmer to each mandi, using openrouteservice.

Places are turned into map points (geocoding), then one request gets all road distances.
Results are saved in the database, so each place is looked up only once.
"""
import json
import re
import urllib.parse
import urllib.request

from fastapi import HTTPException

from app import config, db

GEOCODE_URL = "https://api.heigit.org/pelias/v1/search"
MATRIX_URL = "https://api.heigit.org/openrouteservice/v2/matrix/driving-car"
MAX_NEW_LOOKUPS = 30  # per request, to stay inside the free limits
TOO_WIDE = {"country", "region", "macroregion"}  # a match this wide is useless
ROUGH = {"county", "macrocounty", "postalcode"}


def _call(url: str, body: dict | None = None) -> dict:
    request = urllib.request.Request(url, data=json.dumps(body).encode() if body else None)
    request.add_header("Authorization", config.ORS_API_KEY)
    if body:
        request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def _geocode(query: str, state: str, budget: list[int]):
    """Saved or freshly looked up point. None means the lookup limit was reached."""
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM geo WHERE query = ?", (query,)).fetchone()
    if row:
        return dict(row)
    if budget[0] <= 0:
        return None
    budget[0] -= 1
    params = urllib.parse.urlencode({"text": query, "boundary.country": "IN", "size": 1})
    features = _call(f"{GEOCODE_URL}?{params}").get("features", [])
    point = {"query": query, "lat": None, "lon": None, "label": "", "layer": ""}
    if features:
        props = features[0].get("properties", {})
        region = props.get("region", "").lower()
        same_state = not region or state.lower() in region or region in state.lower()
        if props.get("layer") not in TOO_WIDE and same_state:
            point["lon"], point["lat"] = features[0]["geometry"]["coordinates"][:2]
            point["label"], point["layer"] = props.get("label", query), props.get("layer", "")
    with db.connect() as conn:
        conn.execute("INSERT INTO geo VALUES (?, ?, ?, ?, ?) ON CONFLICT(query) DO UPDATE SET "
                     "lat=excluded.lat, lon=excluded.lon, label=excluded.label, layer=excluded.layer",
                     (query, point["lat"], point["lon"], point["label"], point["layer"]))
    return point


def _locate(queries: list[str], state: str, budget: list[int]):
    """Tries the exact place first, then a wider one. Returns (point, approximate)."""
    for n, query in enumerate(queries):
        point = _geocode(query, state, budget)
        if point is None:
            return None, False
        if point["lat"] is not None:
            return point, n > 0 or point["layer"] in ROUGH
    return {}, False


def address_key(farmer):
    return f"{farmer['address']}, {farmer['district']}, {farmer['state']} {farmer['pincode']}, India"


def _find(farmer: dict, mandis: list[dict], state: str) -> dict:
    budget = [MAX_NEW_LOOKUPS]
    origin_key = address_key(farmer)
    origin, rough_origin = _locate(
        [origin_key, f"{farmer['district']}, {farmer['state']}, India"], farmer["state"], budget)
    if not origin:
        return {"configured": True, "distances": {}, "pending": 0,
                "message": "Your address was not found. Check it in Profile."}

    with db.connect() as conn:
        saved = {r["market_id"]: {"km": r["km"], "approximate": bool(r["approximate"])}
                 for r in conn.execute("SELECT * FROM distances WHERE origin = ?", (origin_key,))}

    new, pending = [], 0
    for m in mandis:
        if m["market_id"] in saved:
            continue
        name = re.sub(r"\(.*?\)|\bAPMC\b", "", m["market"]).strip()
        point, rough = _locate([f"{name}, {m['district']}, {state}, India",
                                f"{m['district']}, {state}, India"], state, budget)
        if point is None:
            pending += 1
        elif point:
            new.append((m["market_id"], point, rough or rough_origin))

    if new:
        points = [[origin["lon"], origin["lat"]]] + [[p["lon"], p["lat"]] for _, p, _ in new]
        data = _call(MATRIX_URL, {"locations": points, "sources": [0], "metrics": ["distance"],
                                  "destinations": list(range(1, len(points))), "units": "km"})
        with db.connect() as conn:
            for (market_id, _, rough), km in zip(new, data["distances"][0]):
                if km is None:
                    continue
                saved[market_id] = {"km": round(km, 1), "approximate": bool(rough)}
                conn.execute("INSERT INTO distances VALUES (?, ?, ?, ?) ON CONFLICT(origin, market_id) "
                             "DO UPDATE SET km=excluded.km, approximate=excluded.approximate",
                             (origin_key, market_id, round(km, 1), int(rough)))

    wanted = {m["market_id"] for m in mandis}
    message = f"Road distances from: {origin['label']}. Check that this is your area."
    if pending:
        message += f" {pending} mandis are still to be looked up; reload after a minute."
    return {"configured": True, "from": origin["label"], "pending": pending, "message": message,
            "distances": {k: v for k, v in saved.items() if k in wanted}}


def to_mandis(farmer: dict, mandis: list[dict], state: str) -> dict:
    empty = {"configured": bool(config.ORS_API_KEY), "distances": {}, "pending": 0}
    if not config.ORS_API_KEY:
        return {**empty, "message": "Distances are off: add ORS_API_KEY to the .env file."}
    if not (farmer["address"] and farmer["district"] and farmer["state"]):
        return {**empty, "message": "Add your address in Profile to see distances."}
    try:
        return _find(farmer, mandis, state)
    except (OSError, ValueError, KeyError):
        raise HTTPException(502, "The distance service is not available right now")
