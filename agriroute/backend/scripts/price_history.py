"""Import Agmarknet-format CSV or report out-of-sample error on stored real prices."""
import argparse
import csv
from datetime import timedelta
from statistics import mean
from itertools import islice

from app import db
from app.services import intelligence, markets
from app.services.forecaster import predict


def backtest(series, horizon):
    errors = []
    for i in range(max(0, len(series)-180), len(series), 7):
        day, actual = series[i]
        prediction = predict(series, day-timedelta(days=horizon), horizon)
        if prediction:
            errors.append(abs(actual-prediction["expected"])/actual)
    return len(errors), round(100*mean(errors), 2) if errors else None


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv")
    parser.add_argument("--evaluate", action="store_true")
    args = parser.parse_args()
    db.init()
    if args.csv:
        with open(args.csv, encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            required = {"commodity", "state", "district", "market", "arrival_date", "modal_price"}
            if not required.issubset(reader.fieldnames or []):
                parser.error("Missing headers. Expected " + ", ".join(sorted(required)))
            accepted = total = 0
            while batch := list(islice(reader, 5000)):
                total += len(batch)
                accepted += markets.save([row for row in batch if row["commodity"]])
            print("Accepted", accepted, "of", total)
            if not accepted:
                parser.error("No supported historical prices found")
    if args.evaluate:
        with db.connect() as conn:
            pairs = conn.execute("SELECT DISTINCT commodity, market_id FROM market_prices "
                                 "WHERE is_sample=0").fetchall()
            print("States, markets:", tuple(conn.execute(
                "SELECT COUNT(DISTINCT state), COUNT(DISTINCT market_id) FROM market_prices "
                "WHERE is_sample=0").fetchone()))
        for crop, key in pairs:
            series = intelligence.history(crop, key)
            for horizon in (7, 14):
                n, error = backtest(series, horizon)
                print(crop, key, horizon, "days, predictions:", n, "MAPE %:", error)
