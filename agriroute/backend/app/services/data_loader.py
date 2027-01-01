"""Reads the CSV files once and keeps them in memory."""
from datetime import timedelta
from functools import lru_cache

import pandas as pd

from app import config


def _read(name: str, required: list[str]) -> pd.DataFrame:
    df = pd.read_csv(config.DATA_DIR / name)
    missing = set(required) - set(df.columns)
    if missing:
        raise ValueError(f"{name} is missing columns: {sorted(missing)}")
    if df[required].isna().any().any():
        raise ValueError(f"{name} has empty values")
    return df


def prices() -> pd.DataFrame:
    """Re-reads prices.csv whenever the file changes, so new data needs no restart."""
    path = config.DATA_DIR / "prices.csv"
    return _prices(str(path), path.stat().st_mtime_ns)


@lru_cache(maxsize=1)
def _prices(path: str, changed: int) -> pd.DataFrame:
    df = _read("prices.csv", ["date", "mandi_id", "modal_price"])
    df["date"] = pd.to_datetime(df["date"], format="%Y-%m-%d").dt.date
    df = df[df["modal_price"] > 0]
    # One price per mandi per day (median across varieties and grades)
    return df.groupby(["mandi_id", "date"], as_index=False)["modal_price"].median()


@lru_cache
def mandis() -> dict:
    df = _read("mandis.csv", ["mandi_id", "name"])
    return {r["mandi_id"]: r["name"] for r in df.to_dict("records")}


@lru_cache
def villages() -> dict:
    df = _read("villages.csv", ["village_id", "name"])
    return {r["village_id"]: r["name"] for r in df.to_dict("records")}


@lru_cache
def vehicles() -> dict:
    df = _read("vehicles.csv", ["vehicle_type", "capacity_kg", "rate_per_km"])
    return {r["vehicle_type"]: r for r in df.to_dict("records")}


@lru_cache
def distances() -> dict:
    df = _read("distances.csv", ["village_id", "mandi_id", "km"])
    return {(r["village_id"], r["mandi_id"]): r["km"] for r in df.to_dict("records")}


@lru_cache
def charges() -> dict:
    df = _read("charges.csv", ["mandi_id", "commission_rate", "loading_per_quintal", "other"])
    return {r["mandi_id"]: r for r in df.to_dict("records")}


def load_all() -> None:
    """Called at startup so that broken files fail early."""
    from app.services import cost_validator

    cost_validator.validate_all(config.DATA_DIR)
    for f in (prices, mandis, villages, vehicles, distances, charges):
        f()


def clear_cache() -> None:
    for f in (_prices, mandis, villages, vehicles, distances, charges):
        f.cache_clear()


def history(mandi_id: str, as_of) -> pd.DataFrame:
    """Prices up to as_of only, so nothing from the future leaks in."""
    df = prices()
    return df[(df["mandi_id"] == mandi_id) & (df["date"] <= as_of)].sort_values("date")


def price_from(mandi_id: str, day):
    """(date, price) of the first trading day on or after day, or None."""
    df = prices()
    df = df[(df["mandi_id"] == mandi_id) & (df["date"] >= day)
            & (df["date"] <= day + timedelta(days=config.STALE_DAYS))]
    if df.empty:
        return None
    row = df.sort_values("date").iloc[0]
    return row["date"], float(row["modal_price"])
