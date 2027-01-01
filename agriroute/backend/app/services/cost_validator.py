# This file enforces the schema, ID regex, uniqueness, numeric bounds, and referential validation for cost/reference CSVs.

from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from app import config
from app.schemas import ID_PATTERN

ID_RE = re.compile(ID_PATTERN)

REQUIRED_COLUMNS: dict[str, list[str]] = {
    "mandis.csv": ["mandi_id", "name"],
    "villages.csv": ["village_id", "name"],
    "vehicles.csv": ["vehicle_type", "capacity_kg", "rate_per_km"],
    "distances.csv": ["village_id", "mandi_id", "km"],
    "charges.csv": ["mandi_id", "commission_rate", "loading_per_quintal", "other"],
}

def _load_table(data_dir: Path, filename: str, required: list[str], errors: list[str]) -> pd.DataFrame | None:
    path = data_dir / filename
    if not path.is_file():
        errors.append(f"{filename}: file not found at {path}")
        return None
    df = pd.read_csv(path)
    missing = sorted(set(required) - set(df.columns))
    if missing:
        errors.append(f"{filename}: missing required columns {missing}")
        return None
    if df.empty:
        errors.append(f"{filename}: table is empty")
        return None
    if df[required].isna().any().any():
        errors.append(f"{filename}: contains missing/NaN values in {required}")
        return None
    return df

def _check_ids(df: pd.DataFrame, col: str, filename: str, errors: list[str]) -> set[str]:
    values = df[col].astype(str).tolist()
    bad = [v for v in values if not ID_RE.fullmatch(v)]
    if bad:
        errors.append(f"{filename}: invalid {col} values {sorted(set(bad))} (must match {ID_PATTERN})")
    return set(values)

def _check_numeric(
    df: pd.DataFrame,
    col: str,
    filename: str,
    errors: list[str],
    *,
    min_val: float | None = None,
    strict_min: bool = False,
    max_val: float | None = None,
    strict_max: bool = False,
) -> None:
    nums = pd.to_numeric(df[col], errors="coerce")
    if nums.isna().any() or not np.isfinite(nums).all():
        errors.append(f"{filename}: column '{col}' contains non-numeric or non-finite values")
        return
    if min_val is not None:
        failed = (nums <= min_val) if strict_min else (nums < min_val)
        if failed.any():
            op = ">" if strict_min else ">="
            errors.append(f"{filename}: column '{col}' must be {op} {min_val}")
    if max_val is not None:
        failed = (nums >= max_val) if strict_max else (nums > max_val)
        if failed.any():
            op = "<" if strict_max else "<="
            errors.append(f"{filename}: column '{col}' must be {op} {max_val}")

def collect_errors(data_dir: Path | None = None, storage_loss_7d: float | None = None) -> list[str]:
    """Return a list of validation error messages (empty list means valid)."""
    folder = Path(data_dir) if data_dir is not None else config.DATA_DIR
    loss = config.STORAGE_LOSS_7D if storage_loss_7d is None else storage_loss_7d
    errors: list[str] = []

    if not (0.0 <= loss < 0.5):
        errors.append(f"config.STORAGE_LOSS_7D={loss} must be in [0.0, 0.5)")

    tables: dict[str, pd.DataFrame] = {}
    for fname, cols in REQUIRED_COLUMNS.items():
        df = _load_table(folder, fname, cols, errors)
        if df is not None:
            tables[fname] = df

    if len(tables) < len(REQUIRED_COLUMNS):
        return errors

    mandis = tables["mandis.csv"]
    villages = tables["villages.csv"]
    vehicles = tables["vehicles.csv"]
    distances = tables["distances.csv"]
    charges = tables["charges.csv"]

    # 1. ID syntax & uniqueness
    mandi_ids = _check_ids(mandis, "mandi_id", "mandis.csv", errors)
    village_ids = _check_ids(villages, "village_id", "villages.csv", errors)
    _check_ids(vehicles, "vehicle_type", "vehicles.csv", errors)
    _check_ids(distances, "village_id", "distances.csv", errors)
    _check_ids(distances, "mandi_id", "distances.csv", errors)
    charge_mandi_ids = _check_ids(charges, "mandi_id", "charges.csv", errors)

    for fname, df, key in [
        ("mandis.csv", mandis, ["mandi_id"]),
        ("villages.csv", villages, ["village_id"]),
        ("vehicles.csv", vehicles, ["vehicle_type"]),
        ("distances.csv", distances, ["village_id", "mandi_id"]),
        ("charges.csv", charges, ["mandi_id"]),
    ]:
        if df.duplicated(subset=key).any():
            errors.append(f"{fname}: duplicate entries found for key {key}")

    # 2. Numeric bounds
    _check_numeric(vehicles, "capacity_kg", "vehicles.csv", errors, min_val=0, strict_min=True, max_val=100_000)
    _check_numeric(vehicles, "rate_per_km", "vehicles.csv", errors, min_val=0, max_val=10_000)
    _check_numeric(distances, "km", "distances.csv", errors, min_val=0, max_val=2_000)
    _check_numeric(charges, "commission_rate", "charges.csv", errors, min_val=0, max_val=0.25, strict_max=True)
    _check_numeric(charges, "loading_per_quintal", "charges.csv", errors, min_val=0, max_val=5_000)
    _check_numeric(charges, "other", "charges.csv", errors, min_val=0, max_val=50_000)

    # 3. Cross-table referential integrity
    extra_charge_mandis = sorted(charge_mandi_ids - mandi_ids)
    missing_charge_mandis = sorted(mandi_ids - charge_mandi_ids)
    if extra_charge_mandis:
        errors.append(f"charges.csv: unknown mandi_id(s) not in mandis.csv: {extra_charge_mandis}")
    if missing_charge_mandis:
        errors.append(f"charges.csv: missing charge rows for mandi_id(s): {missing_charge_mandis}")

    dist_villages = set(distances["village_id"].astype(str))
    dist_mandis = set(distances["mandi_id"].astype(str))
    if extra_v := sorted(dist_villages - village_ids):
        errors.append(f"distances.csv: unknown village_id(s) not in villages.csv: {extra_v}")
    if extra_m := sorted(dist_mandis - mandi_ids):
        errors.append(f"distances.csv: unknown mandi_id(s) not in mandis.csv: {extra_m}")

    actual_pairs = set(zip(distances["village_id"].astype(str), distances["mandi_id"].astype(str)))
    expected_pairs = {(v, m) for v in village_ids for m in mandi_ids}
    if missing_pairs := sorted(expected_pairs - actual_pairs):
        errors.append(f"distances.csv: missing (village_id, mandi_id) pairs: {missing_pairs}")

    return errors

def validate_all(data_dir: Path | None = None, storage_loss_7d: float | None = None) -> None:
    """Raise ValueError if any cost/reference table check fails."""
    errors = collect_errors(data_dir=data_dir, storage_loss_7d=storage_loss_7d)
    if errors:
        raise ValueError("Cost-table validation failed:\n- " + "\n- ".join(errors))


if __name__ == "__main__":
    try:
        validate_all()
        print(f"Cost-table validation passed for {config.DATA_DIR}")
    except ValueError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)