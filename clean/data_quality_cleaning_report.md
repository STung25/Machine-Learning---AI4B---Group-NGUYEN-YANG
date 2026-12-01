# DATA QUALITY & CLEANING REPORT — Konni39 Nha Trang SAPO POS
**Generated:** 2026-12-01 09:20  
**Raw Sales File:** `data/raw/Konni39-SAPO-2026.12.01.xlsx` (sheet `Orders`, header at Excel row 5)  
**Raw Cost File:** `data/raw/Product import price - khuyen mai gia von 0.csv` (1,364 catalog SKUs, 24 promo items with cost=0)  
**Clean Outputs:** `data/clean/sapo_clean.csv` (line-item) & `data/clean/sapo_orders_summary.csv` (order-level)

---

## 1. Dataset Card & Granularity
* **Granularity:** 1 row in `sapo_clean.csv` = **1 product line item inside an order**; 1 row in `sapo_orders_summary.csv` = **1 unique customer order**.
* **Time Period Covered:** `2026-10-09 08:19:00` to `2026-11-30 20:25:00` (53 days; latest day `2026-11-30` runs through 20:25).
* **Volume & Profit Summary:**
  * Raw line rows (after skipping 4 export metadata rows): **5,143**
  * Clean line rows: **4,969** (174 rows removed by documented rules)
  * Clean unique orders: **1,971**
  * Unique SKUs / products: **1,005**
  * Total Net Revenue (no double counting): **291,603,389 VND**
  * Total COGS (Cost of Goods Sold): **226,253,188 VND**
  * Total Gross Profit: **65,350,201 VND** (**22.4%** blended Gross Margin)

---

## 2. Audit of 6 Data Quality Dimensions (Course 2 Standard)

| Dimension | Issue Found in Raw File | Count | Action Taken (Logged Rule) |
| :--- | :--- | ---: | :--- |
| **Structure / Format** | 4 export metadata rows above header | 4 rows | Read with `header=4`; raw file untouched. |
| **Privacy (GDPR)** | Customer PII columns present (`Tên khách hàng`: 442, `Số điện thoại`: 440, `Email`: 0) | 3 cols | **Dropped** all PII columns before saving clean files. |
| **Uniqueness** | Exact duplicate line rows | 3 | Removed exact duplicates (`drop_duplicates()`). |
| **Validity (Status)** | Cancelled orders (`Đã hủy`) | 16 | Excluded cancelled orders; kept `Đã hoàn thành` only. |
| **Validity (Quantity)** | Voided/zero-quantity item lines (`quantity <= 0`) | 60 | Excluded lines with `quantity <= 0`. |
| **Validity (Price)** | Zero-price promotional/gift lines (`unit_price <= 0`) | 5 | Excluded zero-price lines from paid revenue analysis. |
| **Validity (Order Total)** | Completed orders with `order_total_vnd <= 0` (60 orders) | 106 | Excluded zero-total complimentary/voided orders so `line_net_vnd > 0` for all clean rows. |
| **Validity (Outliers)** | POS entry typos with `unit_price < 1,000 VND` (`2` lines), `unit_cost > unit_price` (`41` lines), & negative-margin lines (`119` lines incl. discounts) | 121 | Retained & flagged in audit for transparency. |
| **Completeness** | Missing `Mã SKU` (64), missing `Nhân viên` (392), unmatched cost (31) | 456 | Imputed `"MISSING_SKU"` / `"Unknown"`. Merged `Product import price - khuyen mai gia von 0.csv`: 4,849 Observed (>0), 89 Observed Promo (cost=0), 31 Estimated via category median margin. |
| **Accuracy / Granularity** | Order-level `Tổng tiền` repeated on every line of multi-item orders | All multi-item orders | Computed proportional `line_net_vnd` with 0-VND order reconciliation so `SUM(line_net_vnd) == SUM(order_total_vnd)`. |
| **Consistency** | 16 product names merged after stripping SAPO suffix `- Phiên bản gốc` (`1021 -> 1005` unique names) & unstandardized staff notes | 16 | Merged split variant names into 1005 canonical products, grouped into 8 categories, and standardized `customer_segment`. |
| **Timeliness** | Final day `2026-11-30` ends at 20:25 (full closing day) | 0 partial days | All days retained (`is_partial_day = False`). |

---

## 3. Customer Segmentation Summary (`Observed` POS Notes Only)
* **Observed:** Customer segments parsed directly from POS `staff_note` (`Khách Nga`, `khach viet`, `khach trung/anh/nhat/mi`, `Nhân viên / Nhà mình`). No behavioral estimation was applied.
* **Unannotated (`Unspecified`):** Orders without a nationality note in `staff_note` (e.g., blank note or payment-method-only note).

| Customer Segment | Orders | Share (%) | Net Revenue (VND) |
| :--- | ---: | ---: | ---: |
| Russian | 1,381 | 70.1% | 205,906,310 |
| Unspecified | 387 | 19.6% | 52,853,024 |
| Local_Vietnamese | 151 | 7.7% | 21,964,300 |
| Internal_Staff | 31 | 1.6% | 8,115,155 |
| Other_Tourist | 21 | 1.1% | 2,764,600 |

## 4. Category Breakdown (Clean Data)

| Category (`category_en`) | Line Items | Units Sold | Net Revenue (VND) | Gross Profit (VND) | Margin (%) | Revenue Share (%) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Personal Care & Health | 728 | 795 | 85,257,438 | 17,648,268 | 20.7% | 29.2% |
| Household & Kitchenware | 679 | 823 | 47,658,271 | 10,240,883 | 21.5% | 16.3% |
| Instant Food & Groceries | 431 | 539 | 39,888,708 | 9,475,239 | 23.8% | 13.7% |
| Soft Drinks & Energy | 1,153 | 2,172 | 33,023,673 | 9,037,739 | 27.4% | 11.3% |
| Snacks & Confectionery | 983 | 1,142 | 29,508,465 | 7,761,658 | 26.3% | 10.1% |
| Beer & Alcohol | 244 | 1,255 | 26,423,921 | 3,662,323 | 13.9% | 9.1% |
| Other / General | 342 | 378 | 17,557,509 | 4,134,817 | 23.6% | 6.0% |
| Ice Cream & Dairy | 409 | 831 | 12,285,404 | 3,389,274 | 27.6% | 4.2% |
