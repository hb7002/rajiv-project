"""Offline, temporary demo. No writes to the user's database or CSV files."""
import argparse
import json
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from app import config, db
from app.services import markets


def seed():
    db.init()
    today = config.today()
    rows = []
    trips = {}
    for index, name in enumerate(["Demo A", "Demo B"]):
        key = markets.market_id("Maharashtra", "Nashik", name)
        trips[key] = {"km": 10+30*index, "hours": 1+index, "transport_rs": 300+600*index}
        day = date(today.year-3, 1, 1)
        while day <= today:
            rows.append({"commodity": "Tomato", "market": name, "state": "Maharashtra",
                         "district": "Nashik", "arrival_date": day.strftime("%d/%m/%Y"),
                         "modal_price": 1500+index*200+day.month*40+day.day})
            day += timedelta(days=1)
    markets.save(rows, is_sample=True)
    return {"commodity": "Tomato", "state": "Maharashtra", "quantity_kg": 1000,
            "time_value_per_hour": 50, "storage_loss_7d": .08, "storage_rs_7d": 100,
            "trader_offer_per_kg": 18, "trips": trips}


def main(check):
    with TemporaryDirectory() as folder:
        config.DATABASE_URL = ""
        config.DB_PATH = Path(folder)/"demo.db"
        config.ENV = "development"
        config.OTP_MODE = "console"
        config.ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
        config.ORS_API_KEY = config.TWILIO_TOKEN = config.SARVAM_API_KEY = ""
        from app.main import app
        body = seed()
        key = next(iter(body["trips"]))
        urls = ["/insights/forecast?commodity=Tomato&horizon=14&market_id="+key,
                "/insights/plan?commodity=Tomato&state=Maharashtra&district=Nashik&maturity_days=90"]
        print("Synthetic data only. Example POST /insights/decision")
        print(json.dumps(body, indent=2))
        for url in urls:
            print("http://127.0.0.1:8000"+url)
        if check:
            from fastapi.testclient import TestClient
            with TestClient(app) as client:
                for url in urls + ["/openapi.json"]:
                    client.get(url).raise_for_status()
                result = client.post("/insights/decision", json=body)
                result.raise_for_status()
                print("Demo passed. Advice:", result.json()["advice"])
        else:
            uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    main(parser.parse_args().check)
