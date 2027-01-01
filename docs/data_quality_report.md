# Stage 1 Data Quality Report — Maharashtra Onion Prices (Track 1)

- **Source:** Hugging Face Agmarknet copy (`sainath017/mandi-india-daily-prices-2001-2026`, fallback `Devapriyaraja/mandi-india-daily-prices-2001-2026`)
- **License:** GODL-India (Government Open Data License - India)
- **Date Range Inspected:** `2021-01-01` to `2026-04-20` (78,117 raw Maharashtra Onion rows across 2021–2026 shards)
- **Unit Conversion:** Raw prices are in **INR/quintal** (median ₹1,450/qtl); ETL divides by `100` to output **INR/kg** (median ₹14.50/kg).
- **Arrivals Column:** Not present in the Hugging Face historical copy (`arrivals` stored as null in clean parquet; live arrivals handled by Track 2).

## Cleaning Rules Enforced (`agriroute/ml/etl/historical_etl.py`)
1. Filter `State == "Maharashtra"` and `Commodity == "Onion"` (case-insensitive, whitespace-stripped).
2. Normalize market names: strip trailing `" APMC"` suffix (introduced in late 2025) and map `Ahilyanagar` → `Ahmednagar` without altering distinct towns like `Ahmedpur`.
3. Convert `Min_Price`, `Max_Price`, `Modal_Price` from INR/quintal to INR/kg and drop rows outside `[1.0, 250.0]` INR/kg or violating `min_price <= modal_price <= max_price`.
4. Deduplicate exact `(date, mandi_id, variety, grade, min_price, max_price, modal_price)` rows and aggregate multiple daily variety/grade quotes using the **daily median**.

## Selected 6 Mandis Coverage (Clean Daily Output: 8,029 Rows)
| `mandi_id` | Trading Days | First Date | Last Date | Min (₹/kg) | Median (₹/kg) | Max (₹/kg) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `pune` | 1,408 | 2021-01-01 | 2026-04-20 | 5.00 | 12.50 | 110.00 |
| `kolhapur` | 1,373 | 2021-01-01 | 2026-04-18 | 6.00 | 14.00 | 130.00 |
| `pimpalgaon` | 1,346 | 2021-01-01 | 2026-04-17 | 5.75 | 16.00 | 52.51 |
| `vashi_new_mumbai` | 1,337 | 2021-01-01 | 2026-04-15 | 7.50 | 16.00 | 48.50 |
| `solapur` | 1,285 | 2021-01-01 | 2026-04-15 | 3.00 | 11.50 | 42.00 |
| `lasalgaon` | 1,280 | 2021-01-01 | 2026-04-17 | 4.71 | 15.80 | 55.80 |

*Note: `ahmednagar` was excluded from the core set because it only had 516 trading days (26.7% coverage) and 6 days in 2026.*

## Proposed Untouched Test Window (For Track 2 Lock)
- **Train / Walk-Forward Validation:** `2021-01-01` to `2025-06-30` (4.5 years)
- **Untouched Test Period:** `2025-07-01` to `2026-04-20` (~9.5 months)
