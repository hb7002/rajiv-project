"""Daily India API imports. Run python -m scripts.fetch_mandis --all."""
import argparse
import httpx
import sys
from datetime import datetime, timedelta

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


def refresh(crop, timeout):
    records = markets.fetch_mirror(crop, timeout=timeout)
    if not records:
        print(crop, "no reports. Keeping previous prices.")
        return 0
    n = markets.save(records, commodity=crop, fill_only=True)
    latest = max(datetime.strptime(r["arrival_date"], "%d/%m/%Y").date() for r in records)
    print(crop, "accepted", n, "latest report", latest)
    if n and config.today()-timedelta(days=config.STALE_DAYS) <= latest <= config.today():
        print(crop, "expired rows removed", markets.prune_prices(crop))
        return n
    print(crop, "no recent valid reports. Skipping cleanup.")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--crop", choices=markets.CROPS, action="append")
    ap.add_argument("--all", action="store_true", help="Fetch every supported crop")
    ap.add_argument("--timeout", type=int, default=60, help="Seconds per API attempt")
    ap.add_argument("--check-db", action="store_true", help="Read-only database probe")
    ap.add_argument("--mirror", "--fallback", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.timeout < 1:
        ap.error("Timeout must be positive")
    try:
        if args.check_db and not config.DATABASE_URL and not config.DB_PATH.is_file():
            sys.exit("No local SQLite file. Set DATABASE_URL for PostgreSQL.")
        with db.connect() as conn:
            conn.execute("SELECT 1").fetchone()
        print("Database connected:", "PostgreSQL" if config.DATABASE_URL else "SQLite", flush=True)
        if args.check_db:
            sys.exit(0)
        db.init()
    except Exception as e:
        sys.exit(f"Database connection or setup failed: {type(e).__name__}")
    if args.sample:
        print("Saved FAKE rows:", markets.save(sample_records(), is_sample=True))
    else:
        failed = []
        accepted = 0
        for crop in (markets.CROPS if args.all else args.crop or ["Onion"]):
            try:
                print("Fetching", crop, "from api.dharun.dev", flush=True)
                accepted += refresh(crop, args.timeout)
            except KeyboardInterrupt:
                sys.exit("Cancelled")
            except Exception as exc:
                failed.append(crop)
                print(crop, "refresh failed", type(exc).__name__)
        if failed or not accepted:
            sys.exit("Import incomplete. Check feed freshness and database connectivity.")
