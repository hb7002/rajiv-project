"""Moving average baseline. Member 2 replaces the inside of forecast() later.

Keep the same inputs and outputs and nothing else has to change.
"""
from bisect import bisect_left
from datetime import timedelta

from app.services import data_loader

WINDOW = 7
MIN_ERRORS = 30


def forecast(mandi_id: str, as_of, horizon: int):
    """Return {"expected", "low", "high"} in rupees per kg, or None if too little data."""
    h = data_loader.history(mandi_id, as_of)
    dates, values = list(h["date"]), list(h["modal_price"])
    if len(values) < WINDOW:
        return None

    # How wrong was this method in the past?
    errors = []
    for i in range(WINDOW, len(values) + 1):
        target = dates[i - 1] + timedelta(days=horizon)
        j = bisect_left(dates, target)  # next trading day on or after target
        if j < len(dates):
            errors.append(values[j] - sum(values[i - WINDOW:i]) / WINDOW)
    if len(errors) < MIN_ERRORS:
        return None

    expected = sum(values[-WINDOW:]) / WINDOW
    errors.sort()
    low = expected + errors[int(0.1 * (len(errors) - 1))]
    high = expected + errors[int(0.9 * (len(errors) - 1))]
    return {
        "expected": round(expected, 2),
        "low": round(max(0.0, min(low, expected)), 2),
        "high": round(max(high, expected), 2),
    }
