"""
Track 1 — Stage 1: Reproducible Historical ETL for Maharashtra Onion Prices.

Reads 2021-2026 Hugging Face Agmarknet Parquet shards (downloading if missing),
filters Maharashtra Onion, normalizes market names (strips trailing 'APMC' and
maps 'Ahilyanagar' -> 'Ahmednagar'), converts INR/quintal -> INR/kg, removes
impossible prices & duplicates, aggregates daily median modal prices, and writes:
  1. agriroute/backend/data/processed/onion_clean.parquet  (full clean schema)
  2. agriroute/backend/data/processed/prices_clean.csv     (or data/prices.csv with --write-backend-csv)
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd
from huggingface_hub import hf_hub_download

REPO_ID = "sainath017/mandi-india-daily-prices-2001-2026"
FALLBACK_REPO_ID = "Devapriyaraja/mandi-india-daily-prices-2001-2026"
DEFAULT_YEARS = (2021, 2022, 2023, 2024, 2025, 2026)

# Plausible onion price bounds in INR/kg (INR 100 to INR 25,000 per quintal)
MIN_VALID_PRICE_KG = 1.0
MAX_VALID_PRICE_KG = 250.0

# Canonical display name -> backend mandi_id slug (update if Track 2 adjusts the list)
SELECTED_MANDIS: dict[str, str] = {
    "Lasalgaon": "lasalgaon",
    "Pimpalgaon": "pimpalgaon",
    "Pune": "pune",
    "Solapur": "solapur",
    "Kolhapur": "kolhapur",
    "Vashi New Mumbai": "vashi_new_mumbai",
}

AGRIROUTE_DIR = Path(__file__).resolve().parents[2]
ML_DATA_DIR = AGRIROUTE_DIR / "ml" / "data"
BACKEND_DATA_DIR = AGRIROUTE_DIR / "backend" / "data"


def normalize_market_name(name: str) -> str:
    """Strip whitespace and trailing 'APMC', and normalize Ahilyanagar -> Ahmednagar."""
    cleaned = re.sub(r"\s+", " ", str(name).strip())
    cleaned = re.sub(r"\s+APMC$", "", cleaned, flags=re.IGNORECASE)
    if cleaned.lower() == "ahilyanagar":
        return "Ahmednagar"
    return cleaned


def clean_raw_onion_df(
    df: pd.DataFrame,
    selected_mandis: dict[str, str] = SELECTED_MANDIS,
) -> pd.DataFrame:
    """Filter Maharashtra Onion rows, convert INR/quintal -> INR/kg, and remove bad rows."""
    required = {"State", "Market", "Commodity", "Arrival_Date", "Min_Price", "Max_Price", "Modal_Price"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    work = df.copy()
    mask = (
        work["State"].astype(str).str.strip().str.lower().eq("maharashtra")
        & work["Commodity"].astype(str).str.strip().str.lower().eq("onion")
    )
    work = work.loc[mask].copy()
    if work.empty:
        return pd.DataFrame(
            columns=["date", "mandi_id", "mandi", "district", "variety", "grade",
                     "min_price", "max_price", "modal_price"]
        )

    work["mandi"] = work["Market"].map(normalize_market_name)
    work = work.loc[work["mandi"].isin(selected_mandis)].copy()
    work["mandi_id"] = work["mandi"].map(selected_mandis)

    work["date"] = pd.to_datetime(work["Arrival_Date"], errors="coerce").dt.normalize()
    for src, dst in [("Min_Price", "min_price"), ("Max_Price", "max_price"), ("Modal_Price", "modal_price")]:
        work[dst] = pd.to_numeric(work[src], errors="coerce") / 100.0  # INR/quintal -> INR/kg

    valid = (
        work["date"].notna()
        & work["modal_price"].between(MIN_VALID_PRICE_KG, MAX_VALID_PRICE_KG)
        & (work["min_price"].isna() | work["min_price"].between(MIN_VALID_PRICE_KG, MAX_VALID_PRICE_KG))
        & (work["max_price"].isna() | work["max_price"].between(MIN_VALID_PRICE_KG, MAX_VALID_PRICE_KG))
    )
    work = work.loc[valid].copy()

    bounds_ok = (
        (work["min_price"].isna() | (work["min_price"] <= work["modal_price"]))
        & (work["max_price"].isna() | (work["modal_price"] <= work["max_price"]))
    )
    work = work.loc[bounds_ok].copy()

    for col, src in [("district", "District"), ("variety", "Variety"), ("grade", "Grade")]:
        work[col] = work[src].astype(str).str.strip() if src in work.columns else ""

    work = work.drop_duplicates(
        subset=["date", "mandi_id", "variety", "grade", "min_price", "max_price", "modal_price"]
    )

    cols = ["date", "mandi_id", "mandi", "district", "variety", "grade",
            "min_price", "max_price", "modal_price"]
    return work[cols].sort_values(["mandi_id", "date"]).reset_index(drop=True)


def aggregate_daily_prices(clean_quotes: pd.DataFrame) -> pd.DataFrame:
    """Aggregate variety/grade quotes into one daily median modal price per mandi."""
    if clean_quotes.empty:
        return pd.DataFrame(
            columns=["date", "mandi_id", "mandi", "min_price", "max_price",
                     "modal_price", "quote_count", "arrivals"]
        )

    daily = (
        clean_quotes.groupby(["date", "mandi_id", "mandi"], as_index=False)
        .agg(
            min_price=("min_price", "median"),
            max_price=("max_price", "median"),
            modal_price=("modal_price", "median"),
            quote_count=("modal_price", "size"),
        )
        .sort_values(["mandi_id", "date"])
        .reset_index(drop=True)
    )
    for col in ("min_price", "max_price", "modal_price"):
        daily[col] = daily[col].round(2)
    daily["arrivals"] = pd.NA  # Absent in Hugging Face Agmarknet copy
    return daily


def ensure_raw_parquet(year: int, raw_dir: Path) -> Path:
    """Return local Parquet path for a year, downloading from HF if missing."""
    rel = f"data/mandi_daily_by_year/mandi_daily_{year}.parquet"
    local_path = raw_dir / rel
    if local_path.exists():
        return local_path

    raw_dir.mkdir(parents=True, exist_ok=True)
    last_err: Exception | None = None
    for repo in (REPO_ID, FALLBACK_REPO_ID):
        try:
            downloaded = hf_hub_download(
                repo_id=repo,
                filename=rel,
                repo_type="dataset",
                local_dir=str(raw_dir),
            )
            return Path(downloaded)
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Failed to download {year} shard: {last_err}")


def build_dataset(
    years: tuple[int, ...] = DEFAULT_YEARS,
    raw_dir: Path = ML_DATA_DIR / "raw",
    out_parquet: Path = ML_DATA_DIR / "processed" / "onion_clean.parquet",
    out_prices_csv: Path | None = ML_DATA_DIR / "processed" / "prices_clean.csv",
) -> pd.DataFrame:
    frames = []
    for year in years:
        parquet_path = ensure_raw_parquet(year, raw_dir)
        raw_df = pd.read_parquet(parquet_path)
        cleaned = clean_raw_onion_df(raw_df)
        print(f"[{year}] kept {len(cleaned):,} clean quotes across {cleaned['mandi_id'].nunique()} mandis")
        frames.append(cleaned)

    all_quotes = pd.concat(frames, ignore_index=True)
    daily = aggregate_daily_prices(all_quotes)

    out_parquet.parent.mkdir(parents=True, exist_ok=True)
    daily.to_parquet(out_parquet, index=False)
    print(f"\nWrote {len(daily):,} daily rows -> {out_parquet}")

    if out_prices_csv is not None:
        out_prices_csv.parent.mkdir(parents=True, exist_ok=True)
        backend_df = daily[["date", "mandi_id", "modal_price"]].copy()
        backend_df["date"] = backend_df["date"].dt.strftime("%Y-%m-%d")
        backend_df.to_csv(out_prices_csv, index=False)
        print(f"Wrote {len(backend_df):,} rows -> {out_prices_csv}")

    print("\n=== CLEAN DAILY SUMMARY ===")
    summary = daily.groupby("mandi_id").agg(
        days=("date", "nunique"),
        first_date=("date", "min"),
        last_date=("date", "max"),
        min_rs_kg=("modal_price", "min"),
        median_rs_kg=("modal_price", "median"),
        max_rs_kg=("modal_price", "max"),
    )
    print(summary.to_string())
    return daily


def main() -> None:
    parser = argparse.ArgumentParser(description="Build clean Maharashtra onion dataset (Track 1 Stage 1).")
    parser.add_argument(
        "--write-backend-csv",
        action="store_true",
        help="Also overwrite agriroute/backend/data/prices.csv with the clean daily series.",
    )
    args = parser.parse_args()

    out_csv = (
        BACKEND_DATA_DIR / "prices.csv"
        if args.write_backend_csv
        else ML_DATA_DIR / "processed" / "prices_clean.csv"
    )
    build_dataset(out_prices_csv=out_csv)


if __name__ == "__main__":
    main()