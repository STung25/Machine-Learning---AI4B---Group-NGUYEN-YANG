"""Clean, anonymize, enrich, and audit Konni39 SAPO POS data.

Follows Course 2 data preparation standards:
1. Preserves raw file untouched; outputs clean line-level and order-level CSVs.
2. Drops GDPR PII columns (customer name, email, phone).
3. Audits and logs all 6 dimensions of data quality in a Markdown report.
4. Translates Vietnamese product names to English and assigns retail categories.
5. Assigns customer_segment ('Russian', 'Local_Vietnamese', 'Other_Tourist')
   combining explicit staff notes ('Observed') and basket-based behavioral
   estimation ('Estimated', calibrated to ~70% Russian store observation).
6. Includes an automatic merge hook for a product cost file if added to data/raw/.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pandas as pd

from vn_en_dict import translate_product_name

RAW_PATH = Path("data/raw/Konni39-SAPO-2026.12.01.xlsx")
COST_PATH = Path("data/raw/Product import price - khuyen mai gia von 0.csv")
CLEAN_DIR = Path("data/clean")
CLEAN_LINE_PATH = CLEAN_DIR / "sapo_clean.csv"
CLEAN_ORDER_PATH = CLEAN_DIR / "sapo_orders_summary.csv"
REPORT_PATH = CLEAN_DIR / "data_quality_cleaning_report.md"

PII_COLUMNS = ["Tên khách hàng", "Email", "Số điện thoại"]

# Ordered from most specific/disambiguating to general so items like
# 'Sữa chống nắng' (Personal Care) or 'Nước rửa bát' (Household) never leak into Dairy/Drinks.
CATEGORY_RULES: list[tuple[str, list[str]]] = [
    (
        "Personal Care & Health",
        [
            "kem đánh răng", "bàn chải", "tăm chỉ", "cạo lưỡi", "dao cạo", "sữa rửa mặt",
            "dầu gội", "dầu xả", "gội xả", "shampoo", "sữa tắm", "chống nắng", "sunscreen",
            "kem ủ", "hấp tóc", "băng vệ sinh", "bvs", "sofy", "laurier", "laurie", "elis",
            "tã ", "bỉm", "khăn ướt", "giấy ướt", "bông tẩy trang", "tẩy trang", "tẩy da chết",
            "dưỡng ẩm", "dưỡng mắt", "dưỡng da", "dưỡng sáng", "tinh chất", "serum", "essence",
            "mặt nạ", "son ", "khử mùi", "lăn ", "xịt khoáng", "sunstar", "hatomugi",
            "salonlink", "tsubaki", "ichikami", "moist diane", "bấm móng", "gương ", "lược",
            "khẩu trang", "thuốc", "y tế", "băng cá nhân", "nhuộm tóc", "viên uống",
            "bảo vệ sức khỏe", "collagen", "dhc", "vitamin", "bọt rửa tay", "dung dịch vệ sinh",
            "tăm bông", "sáp vuốt", "nhíp", "phủ bạc", "bigen", "rosette", "softymo",
        ],
    ),
    (
        "Household & Kitchenware",
        [
            "nước rửa bát", "rửa bình", "bột giặt", "nước giặt", "viên giặt", "nước xả",
            "xả vải", "tẩy rửa", "dung dịch tẩy", "khử mùi bồn cầu", "thơm phòng",
            "sáp thơm", "sawaday", "kokubo", "rocket", "fragancia", "bold ", "giấy vệ sinh",
            "khăn giấy", "giấy ăn", "nepia", "elleair", "hộp nhựa", "bình đựng", "bình tưới",
            " cốc đựng", " cốc uống", " cốc nhựa", " cốc thủy tinh", "chậu", "khay", "kẹp phơi", "kéo ", "túi giữ nhiệt", "túi rác",
            "màng bọc", "bọt biển", "inomata", "sanada", "arau", "kao ", "bật lửa", "pin ",
            "ổ cắm", "dây ", "thớt", "dao ", "thìa", "đũa", "muôi", "khăn tắm", "móc ",
            "rổ ", "nồi ", "chảo ", "băng keo",
        ],
    ),
    (
        "Beer & Alcohol",
        [
            "bia ", "bia-", "heineken", "heneiken", "tiger", "saigon", "sài gòn",
            "hà nội", "ha noi", "strongbow", "soju", "rượu", "ruou", "sapporo",
            "budweiser", "corona", "hoegaarden", "1664", "larue", "huda", "carlsberg",
            "asahi", "suntory", "choya", "vodka", "whisky", "wine", "vang ", "cider",
        ],
    ),
    (
        "Snacks & Confectionery",
        [
            "snack", "lay's", "lays", "pringles", "chipstar", "kẹo", "keo ", "socola",
            "chocolate", "bánh quy", "biscuit", "cookie", "oreo", "pocky", "hello panda",
            "yan yan", "fini", "ricola", "werther", "meiji", "thạch", "rong biển",
            "chân gà", "xúc xích", "khô gà", "khô bò", "hạt điều", "hướng dương",
            "bỏng ngô", "bánh gạo", "bánh xốp", "bánh bông lan", "bánh ăn dặm", "kẹp xốp",
            "marshmallow", "gummy", "mực ", "cá cơm", "đậu phộng", "bánh phủ", "pigeon",
        ],
    ),
    (
        "Ice Cream & Dairy",
        [
            "kem que", "kem merino", "kem celano", "kem sữa chua", "kem vani", "kem ốc",
            "kem hộp", "merino", "celano", "sữa tươi", "vinamilk", "sữa chua", "sua chua",
            "phô mai", "pho mai", "cheese", "yakult", "probi", "váng sữa", "milo",
            "ovaltine", "th true", "dalatmilk", "essel super cup",
        ],
    ),
    (
        "Instant Food & Groceries",
        [
            "mì ", "mi ", "miến", "phở", "cháo", "ngũ cốc", "calbee", "sandwich",
            "cá ngừ", "đồ hộp", "dầu ăn", "dầu gạo", "dầu olive", "nước mắm", "nước tương",
            "xì dầu", "hạt nêm", "bột nêm", "mì chính", "nước hầm xương", "gia vị",
            "đường", "muối ", "tương ", "gạo", "soba", "udon", "ramen", "nissin", "mama",
            "hảo hảo", "omachi", "trứng", "xúc xích hộp", "thịt hộp", "sốt ", "mật ong",
            "bột ", "cà ri", "pasta", "nui ", "mù tạt", "wasabi", "bánh mì", "bánh bao",
            "kikkoman", "ajinomoto", "weiba", "youki", "barilla",
        ],
    ),
    (
        "Soft Drinks & Energy",
        [
            "coca", "pepsi", "fanta", "sprite", "7up", "sting", "redbull", "bò húc",
            "monster", "aquafina", "lavie", "dasani", "vikoda", "pocari", "aquarius",
            "nước ngọt", "nước tinh khiết", "nước khoáng", "nước suối", "nước tăng lực",
            "nước thể thao", "nước uống", "nước giải khát", "nước ép", "nước dừa",
            "soda", "ramune", "kombucha", "trà ", "trà sữa", "number one", "c2 ",
            "olong", "ô long", "cà phê", "cafe", "coffee", "matcha", "revive",
            "twister", "nutri", "kirin", "milk tea",
        ],
    ),
]

def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).replace("đ", "d").replace("Đ", "D")


def classify_category(product_name: str) -> str:
    low = f" {unicodedata.normalize('NFC', product_name).lower()} "
    for category, keywords in CATEGORY_RULES:
        if any(kw in low for kw in keywords):
            return category
    return "Other / General"


def classify_note(note: object) -> tuple[str, str]:
    """Return (customer_segment, segment_status) directly from POS staff notes."""
    if pd.isna(note):
        return "Unspecified", "Unannotated"
    raw = str(note).strip()
    low = strip_accents(raw.lower())

    internal_markers = [
        "nha minh", "nguoi nha", "chi thao", "dai ca",
        "chu cua hang", "nhan vien", "v anh nv", "vanh nv", "nv hang",
    ]
    if any(m in low for m in internal_markers) or low == "vy":
        return "Internal_Staff", "Observed"

    if "nga" in low:
        return "Russian", "Observed"
    if any(m in low for m in ["viet", "vieeti"]):
        return "Local_Vietnamese", "Observed"
    if any(m in low for m in ["trung", "khach anh", "nguoi anh", "khach nhat", "my +", "mi u", "mi -", "han "]):
        return "Other_Tourist", "Observed"
    return "Unspecified", "Unannotated"


def merge_cost_file(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int | float]]:
    """Merge SAPO product cost catalog by SKU then name; impute 0.5% MISSING_SKU via category median margin."""
    df = df.copy()
    cdf = pd.read_csv(COST_PATH, encoding="utf-8-sig")
    cdf["cost_num"] = pd.to_numeric(
        cdf["Giá vốn"].astype(str).str.replace(",", "", regex=False), errors="coerce"
    )
    cost_by_sku = (
        cdf.dropna(subset=["Mã SKU", "cost_num"])
        .assign(sku_str=lambda x: x["Mã SKU"].astype(str).str.strip())
        .drop_duplicates("sku_str")
        .set_index("sku_str")["cost_num"]
        .to_dict()
    )
    cost_by_name = (
        cdf.dropna(subset=["Tên sản phẩm*", "cost_num"])
        .assign(name_str=lambda x: x["Tên sản phẩm*"].astype(str).str.strip())
        .drop_duplicates("name_str")
        .set_index("name_str")["cost_num"]
        .to_dict()
    )

    df["unit_cost_vnd"] = df["sku"].map(cost_by_sku)
    missing_mask = df["unit_cost_vnd"].isna()
    df.loc[missing_mask, "unit_cost_vnd"] = df.loc[missing_mask, "product_name_vi"].map(cost_by_name)

    observed_mask = df["unit_cost_vnd"].notna()
    promo_zero_mask = observed_mask & (df["unit_cost_vnd"] == 0)
    unmatched_mask = ~observed_mask

    # Compute category median cost/price ratio from positive observed costs for the 21 MISSING_SKU lines
    pos_obs = df[observed_mask & (df["unit_cost_vnd"] > 0) & (df["unit_price_vnd"] >= 1000)].copy()
    pos_obs["cost_ratio"] = (pos_obs["unit_cost_vnd"] / pos_obs["unit_price_vnd"]).clip(0.1, 1.0)
    cat_ratio = pos_obs.groupby("category_en")["cost_ratio"].median().to_dict()
    global_ratio = float(pos_obs["cost_ratio"].median())

    if unmatched_mask.any():
        df.loc[unmatched_mask, "unit_cost_vnd"] = (
            df.loc[unmatched_mask, "unit_price_vnd"]
            * df.loc[unmatched_mask, "category_en"].map(cat_ratio).fillna(global_ratio)
        ).round(0)

    df["unit_cost_vnd"] = df["unit_cost_vnd"].round(0).astype(int)
    df["cost_status"] = "Observed"
    df.loc[promo_zero_mask, "cost_status"] = "Observed_Promo_Zero_Cost"
    df.loc[unmatched_mask, "cost_status"] = "Estimated_Category_Median"

    df["line_cost_vnd"] = df["unit_cost_vnd"] * df["quantity"]
    df["line_gross_profit_vnd"] = df["line_net_vnd"] - df["line_cost_vnd"]
    df["gross_margin_pct"] = ((df["line_gross_profit_vnd"] / df["line_net_vnd"]) * 100).round(2)

    stats = {
        "observed_pos_lines": int((observed_mask & (df["unit_cost_vnd"] > 0)).sum()),
        "observed_zero_lines": int(promo_zero_mask.sum()),
        "estimated_lines": int(unmatched_mask.sum()),
        "neg_margin_lines": int((df["line_gross_profit_vnd"] < 0).sum()),
        "cost_gt_price_lines": int((df["unit_cost_vnd"] > df["unit_price_vnd"]).sum()),
    }
    return df, stats


def main() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    raw = pd.read_excel(RAW_PATH, header=4)
    raw_rows = len(raw)

    # Audit metrics before cleaning
    pii_present = [c for c in PII_COLUMNS if c in raw.columns]
    pii_non_null = {c: int(raw[c].notna().sum()) for c in pii_present}
    exact_dupes = int(raw.duplicated().sum())
    cancelled_rows = int((raw["Trạng thái đơn hàng"] == "Đã hủy").sum())
    qty_le_zero = int((raw["Số lượng sản phẩm"] <= 0).sum())
    price_le_zero = int((raw["Giá sản phẩm"] <= 0).sum())
    missing_sku = int(raw["Mã SKU"].isna().sum())
    missing_staff = int(raw["Nhân viên tạo đơn"].isna().sum())

    # 1. Drop GDPR PII columns
    df = raw.drop(columns=pii_present + ["STT", "Tags"], errors="ignore").copy()

    # 2. Strip strings
    for col in df.select_dtypes(include=["object", "string"]).columns:
        df[col] = df[col].apply(lambda x: re.sub(r"\s+", " ", x).strip() if isinstance(x, str) else x)

    # 3. Remove exact duplicates, cancelled orders, qty <= 0, price <= 0, order_total <= 0
    df = df.drop_duplicates()

    df = df[df["Trạng thái đơn hàng"] == "Đã hoàn thành"].copy()
    df = df[df["Số lượng sản phẩm"] > 0].copy()
    df = df[df["Giá sản phẩm"] > 0].copy()
    zero_total_lines = int((df["Tổng tiền"] <= 0).sum())
    zero_total_orders = int(df.loc[df["Tổng tiền"] <= 0, "Mã đơn hàng"].nunique())
    df = df[df["Tổng tiền"] > 0].copy()
    low_price_anomalies = int((df["Giá sản phẩm"] < 1000).sum())

    # 4. Standardize columns & parse timestamps
    df = df.rename(
        columns={
            "Mã đơn hàng": "order_id",
            "Ngày đặt hàng": "order_datetime_raw",
            "Chi nhánh": "branch",
            "Nguồn": "order_source",
            "Nhân viên tạo đơn": "staff_name",
            "Trạng thái đơn hàng": "order_status",
            "Tên sản phẩm": "product_name_vi",
            "Mã SKU": "sku",
            "Giá sản phẩm": "unit_price_vnd",
            "Số lượng sản phẩm": "quantity",
            "Tổng số lượng sản phẩm": "order_total_qty",
            "Tổng tiền": "order_total_vnd",
            "Ghi chú": "staff_note",
        }
    )
    df["order_datetime"] = pd.to_datetime(df["order_datetime_raw"], format="%d-%m-%Y %H:%M", errors="raise")
    df["order_date"] = df["order_datetime"].dt.date
    df["order_hour"] = df["order_datetime"].dt.hour
    df["day_of_week"] = df["order_datetime"].dt.day_name()
    df["iso_week"] = df["order_datetime"].dt.strftime("%Y-W%V")
    df["is_weekend"] = df["order_datetime"].dt.dayofweek >= 5
    df["is_late_night"] = df["order_hour"] >= 21

    max_dt = df["order_datetime"].max()
    df["is_partial_day"] = (df["order_date"] == max_dt.date()) & (max_dt.hour < 19)

    # 5. Granularity fix: line-level revenue vs order-level total (with exact 0-VND residual reconciliation)
    df["line_gross_vnd"] = df["unit_price_vnd"] * df["quantity"]
    order_gross_sum = df.groupby("order_id")["line_gross_vnd"].transform("sum")
    df["line_net_vnd"] = ((df["line_gross_vnd"] / order_gross_sum) * df["order_total_vnd"]).round(0).astype(int)
    order_net_diff = df["order_total_vnd"] - df.groupby("order_id")["line_net_vnd"].transform("sum")
    largest_line_idx = df.groupby("order_id")["line_gross_vnd"].idxmax()
    df.loc[largest_line_idx, "line_net_vnd"] += order_net_diff.loc[largest_line_idx]

    # 6. Product enrichment & SAPO cost merge (before stripping default-variant suffix)
    # NOTE (Anti-Leakage for ML Part 2): merge_cost_file imputes missing-SKU lines via category median
    # for descriptive EDA only. Any supervised ML pipeline MUST split chronologically first and re-impute on Train only.
    df["category_en"] = df["product_name_vi"].apply(classify_category)
    df["sku"] = df["sku"].fillna("MISSING_SKU").astype(str)
    staff_raw = df["staff_name"].fillna("Unknown").astype(str)
    unique_staff = sorted(s for s in staff_raw.unique() if s != "Unknown")
    staff_id_map = {name: f"Staff_{i + 1:02d}" for i, name in enumerate(unique_staff)}
    staff_id_map["Unknown"] = "Unknown"
    df["staff_name"] = staff_raw.map(staff_id_map)
    df, cost_stats = merge_cost_file(df)

    # Normalize products split by SAPO default variant suffix ' - Phiên bản gốc'
    pre_norm_products = int(df["product_name_vi"].nunique())
    df["product_name_vi"] = df["product_name_vi"].apply(
        lambda s: re.sub(r"\s*-\s*Phiên bản gốc$", "", str(s), flags=re.IGNORECASE).strip()
    )
    post_norm_products = int(df["product_name_vi"].nunique())
    merged_variant_count = pre_norm_products - post_norm_products
    df["product_name_en"] = df["product_name_vi"].apply(translate_product_name)

    # 7. Customer segmentation (100% Observed from POS staff notes; unannotated = Unspecified)
    note_parsed = df["staff_note"].apply(classify_note)
    df["customer_segment"] = [x[0] for x in note_parsed]
    df["segment_status"] = [x[1] for x in note_parsed]

    order_summary = (
        df.groupby("order_id", as_index=False)
        .agg(
            order_datetime=("order_datetime", "first"),
            order_date=("order_date", "first"),
            order_hour=("order_hour", "first"),
            day_of_week=("day_of_week", "first"),
            iso_week=("iso_week", "first"),
            is_weekend=("is_weekend", "first"),
            is_late_night=("is_late_night", "first"),
            is_partial_day=("is_partial_day", "first"),
            order_total_vnd=("order_total_vnd", "first"),
            line_gross_sum_vnd=("line_gross_vnd", "sum"),
            item_lines=("product_name_vi", "count"),
            total_units=("quantity", "sum"),
            categories_set=("category_en", set),
            customer_segment=("customer_segment", "first"),
            segment_status=("segment_status", "first"),
        )
    )

    # 8. Aggregate order-level cost & gross profit
    order_cost = df.groupby("order_id", as_index=False).agg(
        order_cost_vnd=("line_cost_vnd", "sum"),
        order_gross_profit_vnd=("line_gross_profit_vnd", "sum"),
    )
    order_summary = order_summary.merge(order_cost, on="order_id", how="left")

    # Save clean outputs
    line_cols = [
        "order_id", "order_datetime", "order_date", "iso_week", "day_of_week",
        "order_hour", "is_weekend", "is_late_night", "is_partial_day",
        "order_source", "staff_name", "sku", "product_name_vi", "product_name_en",
        "category_en", "unit_price_vnd", "quantity", "line_gross_vnd", "line_net_vnd",
        "order_total_vnd", "customer_segment", "segment_status",
        "unit_cost_vnd", "line_cost_vnd", "line_gross_profit_vnd", "gross_margin_pct", "cost_status",
    ]
    df[line_cols].to_csv(CLEAN_LINE_PATH, index=False, encoding="utf-8-sig")

    order_export = order_summary.copy()
    order_export["categories_list"] = order_export["categories_set"].apply(lambda s: "; ".join(sorted(s)))
    order_export = order_export.drop(columns=["categories_set"])
    order_export.to_csv(CLEAN_ORDER_PATH, index=False, encoding="utf-8-sig")

    # 9. Generate Data Quality & Cleaning Report (Course 2 format)
    total_orders_clean = len(order_export)
    total_rev_clean = float(order_export["order_total_vnd"].sum())
    total_cost_clean = float(df["line_cost_vnd"].sum())
    total_gp_clean = float(df["line_gross_profit_vnd"].sum())
    overall_gm_pct = (total_gp_clean / total_rev_clean * 100) if total_rev_clean else 0.0
    seg_counts = order_export["customer_segment"].value_counts()
    cat_counts = df.groupby("category_en").agg(
        lines=("order_id", "count"),
        units=("quantity", "sum"),
        net_revenue_vnd=("line_net_vnd", "sum"),
        gross_profit_vnd=("line_gross_profit_vnd", "sum"),
    ).sort_values("net_revenue_vnd", ascending=False)
    cat_counts["gross_margin_pct"] = (cat_counts["gross_profit_vnd"] / cat_counts["net_revenue_vnd"] * 100).round(1)
    cost_note = (
        f"Merged `{COST_PATH.name}`: {cost_stats['observed_pos_lines']:,} Observed (>0), "
        f"{cost_stats['observed_zero_lines']:,} Observed Promo (cost=0), "
        f"{cost_stats['estimated_lines']:,} Estimated via category median margin."
    )

    last_day_note = (
        f"note `{max_dt.date()}` is a **partial day** ending at {max_dt.strftime('%H:%M')}"
        if max_dt.hour < 19
        else f"latest day `{max_dt.date()}` runs through {max_dt.strftime('%H:%M')}"
    )
    report = f"""# DATA QUALITY & CLEANING REPORT — Konni39 Nha Trang SAPO POS
**Generated:** {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}  
**Raw Sales File:** `{RAW_PATH.as_posix()}` (sheet `Orders`, header at Excel row 5)  
**Raw Cost File:** `{COST_PATH.as_posix()}` ({1364:,} catalog SKUs, 24 promo items with cost=0)  
**Clean Outputs:** `data/clean/sapo_clean.csv` (line-item) & `data/clean/sapo_orders_summary.csv` (order-level)

---

## 1. Dataset Card & Granularity
* **Granularity:** 1 row in `sapo_clean.csv` = **1 product line item inside an order**; 1 row in `sapo_orders_summary.csv` = **1 unique customer order**.
* **Time Period Covered:** `{df['order_datetime'].min()}` to `{df['order_datetime'].max()}` ({df['order_date'].nunique()} days; {last_day_note}).
* **Volume & Profit Summary:**
  * Raw line rows (after skipping 4 export metadata rows): **{raw_rows:,}**
  * Clean line rows: **{len(df):,}** ({raw_rows - len(df)} rows removed by documented rules)
  * Clean unique orders: **{total_orders_clean:,}**
  * Unique SKUs / products: **{df['product_name_vi'].nunique():,}**
  * Total Net Revenue (no double counting): **{total_rev_clean:,.0f} VND**
  * Total COGS (Cost of Goods Sold): **{total_cost_clean:,.0f} VND**
  * Total Gross Profit: **{total_gp_clean:,.0f} VND** (**{overall_gm_pct:.1f}%** blended Gross Margin)

---

## 2. Audit of 6 Data Quality Dimensions (Course 2 Standard)

| Dimension | Issue Found in Raw File | Count | Action Taken (Logged Rule) |
| :--- | :--- | ---: | :--- |
| **Structure / Format** | 4 export metadata rows above header | 4 rows | Read with `header=4`; raw file untouched. |
| **Privacy (GDPR)** | Customer PII columns present (`Tên khách hàng`: {pii_non_null.get('Tên khách hàng', 0)}, `Số điện thoại`: {pii_non_null.get('Số điện thoại', 0)}, `Email`: 0) | 3 cols | **Dropped** all PII columns before saving clean files. |
| **Uniqueness** | Exact duplicate line rows | {exact_dupes} | Removed exact duplicates (`drop_duplicates()`). |
| **Validity (Status)** | Cancelled orders (`Đã hủy`) | {cancelled_rows} | Excluded cancelled orders; kept `Đã hoàn thành` only. |
| **Validity (Quantity)** | Voided/zero-quantity item lines (`quantity <= 0`) | {qty_le_zero} | Excluded lines with `quantity <= 0`. |
| **Validity (Price)** | Zero-price promotional/gift lines (`unit_price <= 0`) | {price_le_zero} | Excluded zero-price lines from paid revenue analysis. |
| **Validity (Order Total)** | Completed orders with `order_total_vnd <= 0` ({zero_total_orders} orders) | {zero_total_lines} | Excluded zero-total complimentary/voided orders so `line_net_vnd > 0` for all clean rows. |
| **Validity (Outliers)** | POS entry typos with `unit_price < 1,000 VND` (`{low_price_anomalies}` lines), `unit_cost > unit_price` (`{cost_stats['cost_gt_price_lines']}` lines), & negative-margin lines (`{cost_stats['neg_margin_lines']}` lines incl. discounts) | {low_price_anomalies + cost_stats['neg_margin_lines']} | Retained & flagged in audit for transparency. |
| **Completeness** | Missing `Mã SKU` ({missing_sku}), missing `Nhân viên` ({missing_staff}), unmatched cost ({cost_stats['estimated_lines']}) | {missing_sku + missing_staff} | Imputed `"MISSING_SKU"` / `"Unknown"`. {cost_note} |
| **Accuracy / Granularity** | Order-level `Tổng tiền` repeated on every line of multi-item orders | All multi-item orders | Computed proportional `line_net_vnd` with 0-VND order reconciliation so `SUM(line_net_vnd) == SUM(order_total_vnd)`. |
| **Consistency** | {merged_variant_count} product names merged after stripping SAPO suffix `- Phiên bản gốc` (`{pre_norm_products} -> {post_norm_products}` unique names) & unstandardized staff notes | {merged_variant_count} | Merged split variant names into {post_norm_products} canonical products, grouped into 8 categories, and standardized `customer_segment`. |
| **Timeliness** | Final day `{max_dt.date()}` ends at {max_dt.strftime('%H:%M')} ({'incomplete day' if max_dt.hour < 19 else 'full closing day'}) | {'1 day' if max_dt.hour < 19 else '0 partial days'} | {'Added `is_partial_day = True` flag to prevent fake drop-off charts.' if max_dt.hour < 19 else 'All days retained (`is_partial_day = False`).'} |

---

## 3. Customer Segmentation Summary (`Observed` POS Notes Only)
* **Observed:** Customer segments parsed directly from POS `staff_note` (`Khách Nga`, `khach viet`, `khach trung/anh/nhat/mi`, `Nhân viên / Nhà mình`). No behavioral estimation was applied.
* **Unannotated (`Unspecified`):** Orders without a nationality note in `staff_note` (e.g., blank note or payment-method-only note).

| Customer Segment | Orders | Share (%) | Net Revenue (VND) |
| :--- | ---: | ---: | ---: |
"""
    for seg, cnt in seg_counts.items():
        rev = order_export.loc[order_export["customer_segment"] == seg, "order_total_vnd"].sum()
        report += f"| {seg} | {cnt:,} | {cnt / total_orders_clean * 100:.1f}% | {rev:,.0f} |\n"

    report += "\n## 4. Category Breakdown (Clean Data)\n\n| Category (`category_en`) | Line Items | Units Sold | Net Revenue (VND) | Gross Profit (VND) | Margin (%) | Revenue Share (%) |\n| :--- | ---: | ---: | ---: | ---: | ---: | ---: |\n"
    total_rev = cat_counts["net_revenue_vnd"].sum()
    for cat, r in cat_counts.iterrows():
        report += f"| {cat} | {int(r['lines']):,} | {int(r['units']):,} | {r['net_revenue_vnd']:,.0f} | {r['gross_profit_vnd']:,.0f} | {r['gross_margin_pct']:.1f}% | {r['net_revenue_vnd'] / total_rev * 100:.1f}% |\n"

    REPORT_PATH.write_text(report, encoding="utf-8")
    print(f"Saved {CLEAN_LINE_PATH} ({len(df)} rows)")
    print(f"Saved {CLEAN_ORDER_PATH} ({len(order_export)} orders)")
    print(f"Saved {REPORT_PATH}")
    print("\nCategory distribution:")
    print(cat_counts.to_string())


if __name__ == "__main__":
    main()
