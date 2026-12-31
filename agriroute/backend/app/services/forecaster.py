"""Direct horizon ridge regression on recent relative price changes."""
from bisect import bisect_left
from datetime import timedelta

import numpy as np

from app import config
from app.services import data_loader


def _features(values, i):
    p = values[i]
    return [1., values[i-1]/p - 1, values[i-6]/p - 1,
            sum(values[i-6:i+1])/(7*p) - 1, sum(values[i-13:i+1])/(14*p) - 1]


def _fit(x, y):
    return np.linalg.solve(x.T @ x + np.diag([1., .05, .05, .05, .05]), x.T @ y)


def predict(series, as_of, horizon):
    """Sorted (day, Rs/kg) observations. Hold out recent targets for error estimates."""
    rows = [(d, p) for d, p in series if d <= as_of][-730:]
    if len(rows) < 50 or (as_of - rows[-1][0]).days > config.STALE_DAYS:
        return None
    dates, values = zip(*rows)
    delay = timedelta(days=horizon + (as_of - dates[-1]).days)
    samples = []
    for i in range(13, len(rows)):
        if (dates[i] - dates[i-13]).days > 28:
            continue
        target = dates[i] + delay
        j = bisect_left(dates, target)
        if j < len(rows) and (dates[j] - target).days <= 2:
            samples.append((i, j, _features(values, i), values[j]/values[i] - 1))
    if len(samples) < 40 or (dates[-1] - dates[-14]).days > 28:
        return None
    split = len(samples) - min(60, len(samples)//3)
    # Training labels must already be observable at the first validation origin.
    train = sum(j <= samples[split][0] for _, j, _, _ in samples)
    if train < 20:
        return None
    x = np.array([s[2] for s in samples])
    y = np.array([s[3] for s in samples])
    residuals = y[split:] - x[split:] @ _fit(x[:train], y[:train])
    low, high = np.quantile(residuals, [.1, .9])
    change = float(_fit(x, y) @ _features(values, len(values)-1))
    expected = values[-1] * (1 + change)
    if expected <= 0:
        return None
    return {"expected": round(expected, 2),
            "low": round(max(0., expected + values[-1]*min(0., float(low))), 2),
            "high": round(expected + values[-1]*max(0., float(high)), 2)}


def forecast(mandi_id: str, as_of, horizon: int):
    h = data_loader.history(mandi_id, as_of)
    return predict(zip(h["date"], h["modal_price"]), as_of, horizon)
