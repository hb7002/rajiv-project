import pandas as pd
import pytest

from agriroute.ml.etl.historical_etl import (
    aggregate_daily_prices,
    clean_raw_onion_df,
    normalize_market_name,
)


def test_normalize_market_name():
    assert normalize_market_name("Pune APMC") == "Pune"
    assert normalize_market_name("  Lasalgaon   apmc ") == "Lasalgaon"
    assert normalize_market_name("Ahilyanagar") == "Ahmednagar"
    assert normalize_market_name("Ahilyanagar APMC") == "Ahmednagar"
    assert normalize_market_name("Ahmedpur") == "Ahmedpur"  # Must not be altered


def test_clean_raw_onion_df_units_filters_and_dedup():
    raw = pd.DataFrame(
        [
            # Valid Lasalgaon quote (INR/quintal -> INR/kg)
            {"State": "Maharashtra", "District": "Nashik", "Market": "Lasalgaon",
             "Commodity": "Onion", "Variety": "Red", "Grade": "FAQ",
             "Arrival_Date": "2025-11-01", "Min_Price": 1200, "Max_Price": 1800, "Modal_Price": 1500},
            # Exact duplicate (should be dropped)
            {"State": "Maharashtra", "District": "Nashik", "Market": "Lasalgaon",
             "Commodity": "Onion", "Variety": "Red", "Grade": "FAQ",
             "Arrival_Date": "2025-11-01", "Min_Price": 1200, "Max_Price": 1800, "Modal_Price": 1500},
            # Late-2025 'APMC' suffix variant (should map to pune)
            {"State": "Maharashtra", "District": "Pune", "Market": "Pune APMC",
             "Commodity": "Onion", "Variety": "Local", "Grade": "FAQ",
             "Arrival_Date": "2026-01-10", "Min_Price": 1000, "Max_Price": 1600, "Modal_Price": 1400},
            # Impossible corrupted price (should be dropped)
            {"State": "Maharashtra", "District": "Pune", "Market": "Pune",
             "Commodity": "Onion", "Variety": "Local", "Grade": "FAQ",
             "Arrival_Date": "2025-05-01", "Min_Price": 1000, "Max_Price": 917588483, "Modal_Price": 917588483},
            # Impossible zero/tiny price (should be dropped)
            {"State": "Maharashtra", "District": "Solapur", "Market": "Solapur",
             "Commodity": "Onion", "Variety": "Red", "Grade": "FAQ",
             "Arrival_Date": "2025-05-02", "Min_Price": 1, "Max_Price": 1, "Modal_Price": 1},
            # Inverted bounds min > modal (should be dropped)
            {"State": "Maharashtra", "District": "Solapur", "Market": "Solapur",
             "Commodity": "Onion", "Variety": "Red", "Grade": "FAQ",
             "Arrival_Date": "2025-05-03", "Min_Price": 2000, "Max_Price": 2500, "Modal_Price": 1500},
            # Wrong state / wrong crop (should be dropped)
            {"State": "Gujarat", "District": "Rajkot", "Market": "Lasalgaon",
             "Commodity": "Onion", "Variety": "Red", "Grade": "FAQ",
             "Arrival_Date": "2025-11-01", "Min_Price": 1200, "Max_Price": 1800, "Modal_Price": 1500},
            {"State": "Maharashtra", "District": "Pune", "Market": "Pune",
             "Commodity": "Potato", "Variety": "Local", "Grade": "FAQ",
             "Arrival_Date": "2025-11-01", "Min_Price": 1200, "Max_Price": 1800, "Modal_Price": 1500},
        ]
    )

    clean = clean_raw_onion_df(raw)
    assert len(clean) == 2
    assert set(clean["mandi_id"]) == {"lasalgaon", "pune"}

    lasalgaon_row = clean.loc[clean["mandi_id"] == "lasalgaon"].iloc[0]
    assert lasalgaon_row["modal_price"] == pytest.approx(15.0)
    assert lasalgaon_row["min_price"] == pytest.approx(12.0)
    assert lasalgaon_row["max_price"] == pytest.approx(18.0)


def test_aggregate_daily_prices_uses_median_and_has_no_duplicates():
    quotes = pd.DataFrame(
        [
            {"date": pd.Timestamp("2025-11-01"), "mandi_id": "lasalgaon", "mandi": "Lasalgaon",
             "min_price": 10.0, "max_price": 16.0, "modal_price": 12.0},
            {"date": pd.Timestamp("2025-11-01"), "mandi_id": "lasalgaon", "mandi": "Lasalgaon",
             "min_price": 12.0, "max_price": 18.0, "modal_price": 15.0},
            {"date": pd.Timestamp("2025-11-01"), "mandi_id": "lasalgaon", "mandi": "Lasalgaon",
             "min_price": 14.0, "max_price": 24.0, "modal_price": 21.0},
        ]
    )

    daily = aggregate_daily_prices(quotes)
    assert len(daily) == 1
    assert daily.iloc[0]["modal_price"] == pytest.approx(15.0)
    assert daily.iloc[0]["quote_count"] == 3
    assert daily.duplicated(subset=["date", "mandi_id"]).sum() == 0