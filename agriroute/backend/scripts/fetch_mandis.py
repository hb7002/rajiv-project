"""Fills the mandi list.

    python -m scripts.fetch_mandis --sample   FAKE mandis, needs no key
    python -m scripts.fetch_mandis            real prices, needs DATA_GOV_API_KEY

Run the real one once a day. Each run adds that day's mandis to what is already stored.
"""
import argparse
import sys

from app import config, db
from app.services import markets

SAMPLE = {"Maharashtra": [("Nashik", "Lasalgaon", 1850), ("Nashik", "Pimpalgaon", 1780),
                          ("Pune", "Pune", 2100), ("Solapur", "Solapur", 1600)],
          "Madhya Pradesh": [("Indore", "Indore", 1500), ("Shajapur", "Shujalpur", 1420)],
          "Haryana": [("Panipat", "Panipat", 2300), ("Karnal", "Karnal", 2200)]}


def sample_records() -> list[dict]:
    day = config.today().strftime("%d/%m/%Y")
    return [{"state": state, "district": d, "market": f"{m} (sample)", "arrival_date": day,
             "modal_price": price} for state, items in SAMPLE.items() for d, m, price in items]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true")
    args = ap.parse_args()
    db.init()
    if args.sample:
        print("Saved FAKE rows:", markets.save(sample_records(), is_sample=True))
    else:
        if not config.DATA_GOV_API_KEY:
            sys.exit("Set DATA_GOV_API_KEY first (see README.md)")
        try:
            records = markets.fetch()
        except (OSError, ValueError) as e:
            sys.exit(f"Download failed: {type(e).__name__}")  # never print the key
        print(f"Downloaded {len(records)} rows, saved {markets.save(records)}")
