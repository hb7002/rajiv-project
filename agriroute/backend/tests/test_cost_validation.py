# Tests both the real checked-in 'data/' folder and every failure mode.

from pathlib import Path

import pandas as pd
import pytest

from app.services.cost_validator import collect_errors, validate_all
from scripts.make_sample_data import main as make_data

def test_checked_in_data_folder_is_valid():
    data_dir = Path(__file__).resolve().parent.parent / "data"
    validate_all(data_dir)

def test_sample_data_passes_validation(tmp_path):
    make_data(tmp_path)
    validate_all(tmp_path)

def test_rejects_out_of_range_commission_and_negative_freight(tmp_path):
    make_data(tmp_path)

    charges_path = tmp_path / "charges.csv"
    df = pd.read_csv(charges_path)
    df.loc[0, "commission_rate"] = 0.30
    df.to_csv(charges_path, index=False)

    vehicles_path = tmp_path / "vehicles.csv"
    vdf = pd.read_csv(vehicles_path)
    vdf.loc[0, "rate_per_km"] = -5
    vdf.to_csv(vehicles_path, index=False)

    errors = collect_errors(tmp_path)
    assert any("commission_rate" in e for e in errors)
    assert any("rate_per_km" in e for e in errors)

def test_rejects_invalid_mandi_id_pattern(tmp_path):
    make_data(tmp_path)
    mandis_path = tmp_path / "mandis.csv"
    df = pd.read_csv(mandis_path)
    df.loc[0, "mandi_id"] = "Lasalgaon Mandi"
    df.to_csv(mandis_path, index=False)

    errors = collect_errors(tmp_path)
    assert any("invalid mandi_id" in e for e in errors)

def test_rejects_duplicate_keys(tmp_path):
    make_data(tmp_path)
    charges_path = tmp_path / "charges.csv"
    df = pd.read_csv(charges_path)
    df = pd.concat([df, df.iloc[[0]]], ignore_index=True)
    df.to_csv(charges_path, index=False)

    errors = collect_errors(tmp_path)
    assert any("duplicate entries" in e for e in errors)

def test_rejects_missing_distance_pair_and_orphan_mandi(tmp_path):
    make_data(tmp_path)

    dist_path = tmp_path / "distances.csv"
    ddf = pd.read_csv(dist_path).iloc[1:]
    ddf.to_csv(dist_path, index=False)

    charges_path = tmp_path / "charges.csv"
    cdf = pd.read_csv(charges_path)
    cdf = pd.concat(
        [cdf, pd.DataFrame([{"mandi_id": "unknown_mandi", "commission_rate": 0.02, "loading_per_quintal": 10, "other": 50}])],
        ignore_index=True,
    )
    cdf.to_csv(charges_path, index=False)

    errors = collect_errors(tmp_path)
    assert any("missing (village_id, mandi_id) pairs" in e for e in errors)
    assert any("unknown mandi_id" in e for e in errors)

def test_rejects_invalid_storage_loss(tmp_path):
    make_data(tmp_path)
    with pytest.raises(ValueError, match="STORAGE_LOSS_7D"):
        validate_all(tmp_path, storage_loss_7d=0.6)