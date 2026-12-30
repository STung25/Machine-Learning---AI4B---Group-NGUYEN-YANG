# Konni.39 Nha Trang: Data Dictionary and Source Labels

Every file in this project separates **`Observed`** data (real store POS receipts, October payroll records, and official statistics), **`Estimated`** data (owner utility and market-rent estimates, online wholesale quotes, and pre-split category cost ratios), and **`Simulated`** data (external Russian supermarket benchmark, never mixed into Konni.39 sales or profit totals). Raw SAPO exports containing customer or staff personal details stay offline in `data/raw/` (blocked by `.gitignore`).

| File Path | What One Row Represents | Data Label | How It Is Used |
| :--- | :--- | :---: | :--- |
| `data/clean/sapo_clean.csv` | 1 product line on a receipt (`6,038` lines across `80` full days `2026-10-09`..`2026-12-27` plus 1 flagged partial day `2026-12-28`) | `Observed` *(with 123 `Estimated_Category_Median` cost rows marked in `cost_status`)* | Main anonymized POS line table (`staff_name` replaced with `Staff_01`..`Staff_05`, zero customer PII) |
| `data/clean/sapo_orders_summary.csv` | 1 completed receipt (`2,521` total orders; `2,516` full-day orders) | `Observed` | Receipt-level totals matching `SUM(line_net_vnd)` with `0 VND` gap |
| `data/fixed_costs_config.json` | Monthly store fixed-cost scenarios (`Cash` vs. `Economic` opportunity rent) | `Observed` payroll & `0 VND` POS fee + `Estimated` utilities & opportunity rent | Used in break-even and 6-month cash calculations (`src/11`, `src/17`, `src/19`, `app.py`) |
| `data/part2_store_constraints.json` | 9 shop limits (`Chilled=2`, `AC_Shelf=2`, `Dry=4`, `Budget=3.5M VND`, `Margin>=25%`, `Trigger n>=20`) | `Observed_Owner_Cap` & `Methodological_Guardrail` | Physical shelf and cash limits checked by `src/19` and `app.py` |
| `data/part2_candidate_skus.csv` | 1 candidate Russian product (`NEW_001` to `NEW_007`) with wholesale cost, retail price, pack size (MOQ), shelf life, weekly demand, and cannibalization | `Estimated` *(online distributor prices to be confirmed by physical invoices before buying)* | Input table for selecting the best trial mix and testing changes in `app.py` |
| `data/competitor_matrix.csv` | Nearby Phuoc Long convenience chains vs. downtown Nha Trang Russian food shops | `Observed` | Shows local convenience gap around Phuoc Long |
| `data/evidence_register.csv` | `15` verified sources (`EVD_001` to `EVD_015` with article/DOI links, dates, and geography) | `Observed` / `Vendor-Reported` / `Preprint` | Academic, legal, and market reference list |
| `data/russian_supermarket_benchmark_transactions.csv` | `105,000` synthetic Russian basket lines (`37,829` orders) | `Simulated` *(Kept strictly separate)* | External reference for general Russian basket habits only; never mixed into Konni.39 sales |

## Main Columns in `data/clean/sapo_clean.csv`
- `order_id`: Unique SAPO receipt code.
- `order_datetime`, `order_date`, `iso_week`, `day_of_week`, `order_hour`: Local date and time (`UTC+7`).
- `is_partial_day`: `True` only when an export ended before 19:00 (`2026-12-28`, 5 orders); excluded from daily averages and weekly models.
- `staff_name`: Anonymous cashier code (`Staff_01`..`Staff_05` or `Unknown`).
- `sku`, `product_name_vi`, `product_name_en`, `category_en`: Product barcode (`MISSING_SKU` for quick entries without a barcode), cleaned Vietnamese name, English name, and product category.
- `unit_price_vnd`, `quantity`, `line_gross_vnd`, `line_net_vnd`, `order_total_vnd`: Item price and discount-adjusted line sales in gross VND (`SUM(line_net_vnd) == SUM(order_total_vnd)`).
- `unit_cost_vnd`, `line_cost_vnd`, `line_gross_profit_vnd`, `gross_margin_pct`, `cost_status`: Unit cost and gross profit; `cost_status` separates `Observed`, `Observed_Promo_Zero_Cost`, and `Estimated_Category_Median` (estimated using `Oct-Nov` category medians only).
- `customer_segment`, `segment_status`: `Observed` cashier notes (`Russian`, `Local_Vietnamese`, `Other_Tourist`, `Internal_Staff`) vs. `Unspecified` (`Unannotated`).
