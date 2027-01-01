# AgriRoute Shared Problem Log

## 1. Late-2025 Market Name Break (`" APMC"` Suffix)
- **What broke:** Every top Maharashtra onion mandi appeared to stop reporting around `2025-11-04`, even though 2026 data existed through `2026-04-20`.
- **How we found it:** Inspected 2026 `Market` value counts directly and saw Agmarknet appended `" APMC"` to market names (e.g., `Pune` → `Pune APMC`, `Kolhapur` → `Kolhapur APMC`).
- **How we fixed it:** Added `normalize_market_name()` in `agriroute/ml/etl/historical_etl.py` to strip trailing `APMC` (case-insensitive) and covered it in `agriroute/ml/tests/test_etl.py`.

## 2. Corrupted Extreme Prices in Raw Agmarknet Data
- **What broke:** Raw Maharashtra onion `Modal_Price` values ranged from `₹1.0` to `₹917,588,483.0` per quintal.
- **How we found it:** Summary min/median/max check during Stage 1 inspection.
- **How we fixed it:** Enforced plausible bounds (`₹1.0–₹250.0/kg` after dividing by 100) and `min_price <= modal_price <= max_price` checks in `clean_raw_onion_df()`, with unit tests verifying both extremes and inverted bounds are dropped.

## 3. Sparse Coverage for Ahmednagar
- **What broke:** `Ahmednagar` (even after merging `Ahmednagar APMC` and `Ahilyanagar`) only had 516 trading days (26.7% coverage) and 6 days in 2026, which would frequently trigger the >3-day stale-data block.
- **How we found it:** Per-mandi coverage table across 2021–2026.
- **How we fixed it:** Proposed replacing `ahmednagar` with high-coverage mandis `kolhapur` (70.9%) and `vashi_new_mumbai` (69.1%) for a 6-mandi core set.
