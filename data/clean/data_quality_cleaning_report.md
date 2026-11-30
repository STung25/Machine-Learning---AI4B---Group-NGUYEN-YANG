# DATA QUALITY & CLEANING REPORT — Konni39 Nha Trang SAPO POS
**Generated:** 2026-11-29 16:45  
**Raw Sales File:** `data/raw/Konni39_SAPO_1xlsx.xlsx` (sheet `Orders`, header at Excel row 5)  
**Raw Cost File:** `data/raw/Product import price - khuyen mai gia von 0.csv` (1,364 catalog SKUs, 24 promo items with cost=0)  
**Clean Outputs:** `data/clean/sapo_clean.csv` (line-item) & `data/clean/sapo_orders_summary.csv` (order-level)

---

## 1. Dataset Card & Granularity
* **Granularity:** 1 row in `sapo_clean.csv` = **1 product line item inside an order**; 1 row in `sapo_orders_summary.csv` = **1 unique customer order**.
* **Time Period Covered:** `2026-10-09 08:19:00` to `2026-11-21 16:44:00` (44 days; note `2026-11-21` is a **partial day** ending at 16:44).
* **Volume & Profit Summary:**
  * Raw line rows (after skipping 4 export metadata rows): **4,693**
  * Clean line rows: **4,544** (149 rows removed by documented rules)
  * Clean unique orders: **1,769**
  * Unique SKUs / products: **971**
  * Total Net Revenue (no double counting): **266,560,539 VND**
  * Total COGS (Cost of Goods Sold): **208,172,727 VND**
  * Total Gross Profit: **58,387,817 VND** (**21.9%** blended Gross Margin)

---

## 2. Audit of 6 Data Quality Dimensions (Course 2 Standard)

| Dimension | Issue Found in Raw File | Count | Action Taken (Logged Rule) |
| :--- | :--- | ---: | :--- |
| **Structure / Format** | 4 export metadata rows above header | 4 rows | Read with `header=4`; raw file untouched. |
| **Privacy (GDPR)** | Customer PII columns present (`Tên khách hàng`: 340, `Số điện thoại`: 338, `Email`: 0) | 3 cols | **Dropped** all PII columns before saving clean files. |
| **Uniqueness** | Exact duplicate line rows | 3 | Removed exact duplicates (`drop_duplicates()`). |
| **Validity (Status)** | Cancelled orders (`Đã hủy`) | 5 | Excluded cancelled orders; kept `Đã hoàn thành` only. |
| **Validity (Quantity)** | Voided/zero-quantity item lines (`quantity <= 0`) | 49 | Excluded lines with `quantity <= 0`. |
| **Validity (Price)** | Zero-price promotional/gift lines (`unit_price <= 0`) | 5 | Excluded zero-price lines from paid revenue analysis. |
| **Validity (Order Total)** | Completed orders with `order_total_vnd <= 0` (54 orders) | 92 | Excluded zero-total complimentary/voided orders so `line_net_vnd > 0` for all clean rows. |
| **Validity (Outliers)** | POS entry typos with `unit_price < 1,000 VND` (`2` lines) & `unit_cost > unit_price` (`111` lines, e.g., pack vs. box cost) | 113 | Retained & flagged in audit for transparency. |
| **Completeness** | Missing `Mã SKU` (50), missing `Nhân viên` (392), unmatched cost (21) | 442 | Imputed `"MISSING_SKU"` / `"Unknown"`. Merged `Product import price - khuyen mai gia von 0.csv`: 4,445 Observed (>0), 78 Observed Promo (cost=0), 21 Estimated via category median margin. |
| **Accuracy / Granularity** | Order-level `Tổng tiền` repeated on every line of multi-item orders | All multi-item orders | Computed proportional `line_net_vnd` per item so `SUM(line_net_vnd) == SUM(order_total_vnd)`. |
| **Consistency** | 16 products split by SAPO suffix `- Phiên bản gốc` (`987 -> 971` SKUs) & unstandardized staff notes | 16 SKUs | Merged split variant names into 971 canonical SKUs, grouped into 8 categories, and standardized `customer_segment`. |
| **Timeliness** | Final day `2026-11-21` ends at 16:44 (incomplete day) | 1 day | Added `is_partial_day = True` flag to prevent fake drop-off charts. |

---

## 3. Customer Segmentation Summary (`Observed` POS Notes Only)
* **Observed:** Customer segments parsed directly from POS `staff_note` (`Khách Nga`, `khach viet`, `khach trung/anh/nhat/mi`, `Nhân viên / Nhà mình`). No behavioral estimation was applied.
* **Unannotated (`Unspecified`):** Orders without a nationality note in `staff_note` (e.g., blank note or payment-method-only note).

| Customer Segment | Orders | Share (%) | Net Revenue (VND) |
| :--- | ---: | ---: | ---: |
| Russian | 1,248 | 70.5% | 194,104,010 |
| Unspecified | 378 | 21.4% | 52,236,024 |
| Local_Vietnamese | 110 | 6.2% | 13,612,800 |
| Internal_Staff | 17 | 1.0% | 4,074,105 |
| Other_Tourist | 16 | 0.9% | 2,533,600 |

## 4. Category Breakdown (Clean Data)

| Category (`category_en`) | Line Items | Units Sold | Net Revenue (VND) | Gross Profit (VND) | Margin (%) | Revenue Share (%) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Personal Care & Health | 675 | 736 | 76,469,634 | 15,089,931 | 19.7% | 28.7% |
| Household & Kitchenware | 647 | 791 | 45,053,475 | 9,439,201 | 21.0% | 16.9% |
| Instant Food & Groceries | 393 | 487 | 36,510,059 | 8,525,414 | 23.4% | 13.7% |
| Soft Drinks & Energy | 1,068 | 2,048 | 31,023,873 | 8,500,547 | 27.4% | 11.6% |
| Snacks & Confectionery | 872 | 997 | 26,729,471 | 7,060,812 | 26.4% | 10.0% |
| Beer & Alcohol | 223 | 1,153 | 24,232,124 | 3,359,923 | 13.9% | 9.1% |
| Other / General | 304 | 334 | 15,603,103 | 3,525,530 | 22.6% | 5.9% |
| Ice Cream & Dairy | 362 | 732 | 10,938,805 | 2,886,459 | 26.4% | 4.1% |
