# Konni.39 Nha Trang: Product Selection and Weekly Order Tool

**Course:** Machine Learning and Deep Learning (Prof. Aomar Osmani), MSc Artificial Intelligence for Business (INSA Rouen & NEOMA Business School)  
**Group:** `NGUYEN - YANG` | **Academic Year:** 2026-2027  

## 1. Project Summary
Konni.39 is a small neighborhood convenience store on the ground floor of an apartment building in **Phuoc Long Ward, Nha Trang**, serving Russian-speaking residents and local customers. Using **80 full operating days** of cleaned SAPO POS receipts (`2026-10-09` to `2026-12-27`, `2,516` full-day orders, `6,031` item lines; `2,521` total orders including the partial export day `2026-12-28`), we built an offline Python and Streamlit decision tool (`app.py`):
- **Top-20 Weekly Reorder Forecast (`src/18_demand_forecasting.py`):** Chronological split (`2026-W42..W49` for training, `2026-W50..W52` for out-of-time testing), selecting Top-20 items on training weeks only, filling `0` for zero-sale weeks before computing lags, and comparing a simple 5-leaf regression tree (`models/top20_demand_tree.joblib`) against historical averages, last-week ordering, and 2-week rolling medians (`Table 3A`).
- **Russian Product Selection and 6-Month Cash Check (`src/19_profit_assortment_optimizer.py`):** Checks all `128` combinations of 7 candidate Russian items under 3 separate storage limits (Chilled Fridge `2-8C`, Air-Conditioned Shelf, and Dry Shelf), a `3,500,000 VND` first-batch cash cap, a `25%` minimum margin rule, cannibalization deductions, zero staff-pay double-counting, and shelf-life expiry checks, paired with a 180-day cash and stock ledger matching accounting profit with `0 VND` difference (`Table 3B` and `+-20%` sensitivity analysis).
- **Interactive Streamlit Tool and Owner Log (`app.py`):** Lets the shop owner test different shelf limits, budgets, wholesale prices, weekly reorder quantities, and bad-item stress tests (`Go / Revise / No-Go`), compare 3 budget options, check market sources (`EVD_001` to `EVD_015`), and save manual order changes (`models/decision_audit_log.csv` and `.jsonl`).

## 2. Repository Structure
- `app.py` : Offline Streamlit tool (4 tabs plus saved owner decision log).
- `src/` : Data cleaning, break-even, basket mining, weekly demand forecast, product selection, charts, and report/slide scripts (`src/01` to `src/22`).
- `data/clean/` & `data/` : Anonymized POS CSVs (`sapo_clean.csv`, `sapo_orders_summary.csv`), fixed-cost and store-limit JSON files, candidate product quotes, nearby competitor list, verified source list (`EVD_001` to `EVD_015`), and `data/DATA_DICTIONARY.md`. *(Raw SAPO files stay offline via `.gitignore`).*
- `models/` : Saved `.joblib` regression tree, text rules, 80-day validated basket pairs, Table 3A and 3B results, 6-month cash ledger, sensitivity table, and owner decision logs.
- `figures/` : Store data charts and model comparison figures (`01` to `09`).
- `tests/` : Automated Python checks for privacy, revenue matching, cash balance, and bad-item rejection (`test_part2_engine.py` and `test_guardrails.py`).

## 3. How to Run Locally (Offline, No API Keys Needed)
```bash
pip install -r requirements.txt

# Run weekly forecast, product selection, cash check, and charts
python3 src/18_demand_forecasting.py
python3 src/19_profit_assortment_optimizer.py
python3 src/20_part2_visualizations.py

# Run automated safety checks
python3 tests/test_part2_engine.py

# Open the interactive store tool
streamlit run app.py
```
