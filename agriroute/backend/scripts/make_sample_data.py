"""Creates FAKE data so the app runs before Member 1's files are ready.

It overwrites the CSV files in the data folder. Do not run it after adding real data.
"""
import csv
import math
import random
from datetime import date, timedelta

from app import config

MANDIS = {"lasalgaon": ("Lasalgaon", 18, 30), "pimpalgaon": ("Pimpalgaon", 17.5, 22),
          "pune": ("Pune", 20, 210), "solapur": ("Solapur", 16, 360),
          "ahmednagar": ("Ahmednagar", 17, 150)}


def write(folder, name, header, rows):
    with open(folder / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def main(folder=config.DATA_DIR, end=None):
    random.seed(1)
    end = end or config.today()
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for mid, (_, base, _) in MANDIS.items():
        for i in range(400, -1, -1):
            d = end - timedelta(days=i)
            price = base + 3 * math.sin(i / 30) + random.uniform(-1, 1)
            rows.append([d.isoformat(), mid, round(price, 2)])
    write(folder, "prices.csv", ["date", "mandi_id", "modal_price"], rows)
    write(folder, "mandis.csv", ["mandi_id", "name"], [[k, v[0]] for k, v in MANDIS.items()])
    write(folder, "villages.csv", ["village_id", "name"], [["v1", "Sample village"]])
    write(folder, "vehicles.csv", ["vehicle_type", "capacity_kg", "rate_per_km"],
          [["pickup", 1500, 22], ["tempo", 3000, 30], ["truck", 10000, 55]])
    write(folder, "distances.csv", ["village_id", "mandi_id", "km"],
          [["v1", k, v[2]] for k, v in MANDIS.items()])
    write(folder, "charges.csv", ["mandi_id", "commission_rate", "loading_per_quintal", "other"],
          [[k, 0.04, 15, 100] for k in MANDIS])
    print(f"FAKE sample data written to {folder}")


if __name__ == "__main__":
    main()
