"""Idempotent, zero-leakage merge of December 2026 SAPO POS export & Part 2 configs.

Preserves the exact audited Oct–Nov baseline (1,971 orders, 4,969 lines, 53 full days
through 2026-11-30) while appending non-overlapping December orders (2026-12-01 onward):
1. Recovers the exact deterministic Staff_01..Staff_05 mapping via overlapping order_ids
   without hardcoding raw staff names or retaining any customer PII.
2. Flags partial export cutoff days (max_hour < 19, e.g., 2026-12-28 last receipt 17:18, exported 17:36)
   so weekly forecasting and daily run-rate metrics exclude incomplete days.
3. Anti-leakage cost imputation: unmatched new December SKUs are imputed strictly using
   category median cost/price ratios learned from Observed Oct–Nov rows only.
4. Exports clean 100% English Part 2 config files (`data/part2_store_constraints.json`
   and `data/part2_candidate_skus.csv`) from the finalized owner input form.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import openpyxl
import pandas as pd

from vn_en_dict import translate_product_name

# Reuse exact classification & note rules from 02_clean_and_enrich
import importlib.util

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SPEC_02 = importlib.util.spec_from_file_location(
    "clean02", PROJECT_ROOT / "src" / "02_clean_and_enrich.py"
)
MOD_02 = importlib.util.module_from_spec(SPEC_02)
assert SPEC_02.loader is not None
SPEC_02.loader.exec_module(MOD_02)

CLEAN_DIR = PROJECT_ROOT / "data" / "clean"
CLEAN_LINE_PATH = CLEAN_DIR / "sapo_clean.csv"
CLEAN_ORDER_PATH = CLEAN_DIR / "sapo_orders_summary.csv"
COST_PATH = PROJECT_ROOT / "data" / "raw" / "Product import price - khuyen mai gia von 0.csv"
OLD_RAW_OCT_NOV21 = PROJECT_ROOT / "data" / "raw" / "Konni39_SAPO_1xlsx.xlsx"

DEC_RAW_CANDIDATES = [
    PROJECT_ROOT / "Tong Don Hang - Tu 30-11-2026.xlsx",
    PROJECT_ROOT / "data" / "raw" / "Tong Don Hang - Tu 30-11-2026.xlsx",
]
FORM_XLSX = PROJECT_ROOT / "data" / "Konni39_Part2_Input_Form.xlsx"
OUT_CONSTRAINTS_JSON = PROJECT_ROOT / "data" / "part2_store_constraints.json"
OUT_CANDIDATES_CSV = PROJECT_ROOT / "data" / "part2_candidate_skus.csv"
OUT_POS_SUMMARY_JSON = PROJECT_ROOT / "models" / "part2_pos_and_breakeven_summary.json"


def export_part2_configs() -> tuple[dict, pd.DataFrame]:
    """Export clean 100% English Part 2 store constraints and candidate SKU tables."""
    defaults_constraints = {
        "CAP_FRIDGE_SLOTS": {"value": 2, "unit": "SKU slots", "status": "Observed_Owner_Cap", "description": "Available chilled fridge (2-8C) slots reserved for trial items"},
        "CAP_AC_SLOTS": {"value": 2, "unit": "SKU slots", "status": "Observed_Owner_Cap", "description": "Available air-conditioned shelf slots reserved for heat-sensitive confectionery"},
        "CAP_DRY_SLOTS": {"value": 4, "unit": "SKU slots", "status": "Observed_Owner_Cap", "description": "Available dry ambient shelf slots reserved for packaged trial groceries/drinks"},
        "MAX_TRIAL_BUDGET_VND": {"value": 3500000, "unit": "VND", "status": "Observed_Owner_Cap", "description": "Maximum working capital allocated to the first trial wholesale batch"},
        "REORDER_CADENCE_DAYS": {"value": 7, "unit": "Days", "status": "Observed_Workflow", "description": "Weekly stock review and supplier reorder cycle"},
        "MIN_GROSS_MARGIN_PCT": {"value": 0.25, "unit": "Ratio", "status": "Observed_Owner_Rule", "description": "Minimum gross margin threshold for imported trial items (above 22.41% Oct-Nov and 23.24% 80-day store baselines)"},
        "MIN_HOLDOUT_TRIGGER_N": {"value": 20, "unit": "Orders", "status": "Methodological_Guardrail", "description": "Minimum out-of-time antecedent order count required to trust a basket rule"},
        "STAFF_HANDLING_COST_VND": {"value": 0, "unit": "VND/unit", "status": "Observed_Payroll_Rule", "description": "Extra variable cashier handling cost per unit (0 VND because full shift payroll is in fixed cost F)"},
        "TAX_PRICE_BASIS": {"value": "Gross_VAT_Inclusive_VND", "unit": "Basis", "status": "Observed_Accounting_Rule", "description": "Both retail POS prices and landed distributor quotes are evaluated in gross VAT-inclusive VND"},
    }

    sku_defaults = [
        {"product_id": "NEW_001", "product_name_en": "Rye Bread Croutons (Kirieshki)", "product_name_ru": "Сухарики Кириешки", "category": "Snacks & Confectionery", "storage_type": "Dry", "wholesale_cost_vnd": 12000, "retail_price_vnd": 25000, "moq_units": 30, "shelf_life_days": 180, "est_weekly_demand_units": 18, "cannibalization_pct": 0.08, "data_status": "Estimated", "supplier_source": "Russian Mart VN / HavaMall"},
        {"product_id": "NEW_002", "product_name_en": "Smoked Braid Cheese (Chechil)", "product_name_ru": "Сыр Чечил копченый", "category": "Ice Cream & Dairy", "storage_type": "Chilled", "wholesale_cost_vnd": 38000, "retail_price_vnd": 65000, "moq_units": 15, "shelf_life_days": 45, "est_weekly_demand_units": 9, "cannibalization_pct": 0.05, "data_status": "Estimated", "supplier_source": "Vua Thuc Pham Nga"},
        {"product_id": "NEW_003", "product_name_en": "Buckwheat Grain (Grechka 800g)", "product_name_ru": "Гречка крупа", "category": "Instant Food & Groceries", "storage_type": "Dry", "wholesale_cost_vnd": 45000, "retail_price_vnd": 80000, "moq_units": 12, "shelf_life_days": 270, "est_weekly_demand_units": 6, "cannibalization_pct": 0.05, "data_status": "Estimated", "supplier_source": "Russian Mart VN / Shopee"},
        {"product_id": "NEW_004", "product_name_en": "Hunting Sausages / Mini Salami", "product_name_ru": "Охотничьи колбаски", "category": "Ice Cream & Dairy", "storage_type": "Chilled", "wholesale_cost_vnd": 55000, "retail_price_vnd": 95000, "moq_units": 15, "shelf_life_days": 35, "est_weekly_demand_units": 8, "cannibalization_pct": 0.10, "data_status": "Estimated", "supplier_source": "Vua Thuc Pham Nga"},
        {"product_id": "NEW_005", "product_name_en": "Russian Bread Kvass Drink (500ml)", "product_name_ru": "Квас хлебный", "category": "Soft Drinks & Energy", "storage_type": "Dry", "wholesale_cost_vnd": 25000, "retail_price_vnd": 45000, "moq_units": 24, "shelf_life_days": 180, "est_weekly_demand_units": 14, "cannibalization_pct": 0.12, "data_status": "Estimated", "supplier_source": "WinMart / Russian Mart VN"},
        {"product_id": "NEW_006", "product_name_en": "Alenka Milk Chocolate (100g)", "product_name_ru": "Шоколад Алёнка", "category": "Snacks & Confectionery", "storage_type": "AC_Shelf", "wholesale_cost_vnd": 22000, "retail_price_vnd": 40000, "moq_units": 20, "shelf_life_days": 180, "est_weekly_demand_units": 12, "cannibalization_pct": 0.10, "data_status": "Estimated", "supplier_source": "HavaMall / Shopee"},
        {"product_id": "NEW_007", "product_name_en": "Russian Sweetened Condensed Milk", "product_name_ru": "Сгущённое молоко", "category": "Instant Food & Groceries", "storage_type": "Dry", "wholesale_cost_vnd": 28000, "retail_price_vnd": 48000, "moq_units": 24, "shelf_life_days": 360, "est_weekly_demand_units": 7, "cannibalization_pct": 0.05, "data_status": "Estimated", "supplier_source": "Vua Thuc Pham Nga"},
    ]

    if FORM_XLSX.exists():
        wb = openpyxl.load_workbook(FORM_XLSX, data_only=True)
        ws1 = wb["1_Store_Constraints"]
        for r in range(5, 15):
            pid = ws1.cell(r, 1).value
            user_val = ws1.cell(r, 4).value
            if pid in defaults_constraints and user_val not in (None, ""):
                defaults_constraints[pid]["value"] = user_val

        ws2 = wb["2_Candidate_Products"]
        parsed_rows = []
        by_id = {d["product_id"]: d for d in sku_defaults}
        for r in range(5, 15):
            pid = ws2.cell(r, 1).value
            pname = ws2.cell(r, 2).value
            if not pid or not pname:
                continue
            base = by_id.get(str(pid), {}).copy()
            parsed_rows.append(
                {
                    "product_id": str(pid),
                    "product_name_en": str(pname).strip(),
                    "product_name_ru": str(ws2.cell(r, 3).value or base.get("product_name_ru", "")).strip(),
                    "category": str(ws2.cell(r, 4).value or base.get("category", "Snacks & Confectionery")).strip(),
                    "storage_type": str(ws2.cell(r, 5).value or base.get("storage_type", "Dry")).strip(),
                    "wholesale_cost_vnd": int(round(float(ws2.cell(r, 6).value))),
                    "retail_price_vnd": int(round(float(ws2.cell(r, 7).value))),
                    "moq_units": int(round(float(ws2.cell(r, 9).value))),
                    "shelf_life_days": int(round(float(ws2.cell(r, 11).value))),
                    "est_weekly_demand_units": float(ws2.cell(r, 12).value),
                    "cannibalization_pct": float(ws2.cell(r, 14).value),
                    "data_status": str(ws2.cell(r, 15).value or "Estimated").strip(),
                    "supplier_source": str(ws2.cell(r, 16).value or base.get("supplier_source", "")).strip(),
                }
            )
        if parsed_rows:
            sku_defaults = parsed_rows

    cand_df = pd.DataFrame(sku_defaults)
    cand_df["unit_gross_profit_vnd"] = cand_df["retail_price_vnd"] - cand_df["wholesale_cost_vnd"]
    cand_df["gross_margin_pct"] = ((cand_df["unit_gross_profit_vnd"] / cand_df["retail_price_vnd"]) * 100.0).round(2)
    cand_df["min_batch_capital_vnd"] = cand_df["wholesale_cost_vnd"] * cand_df["moq_units"]
    cand_df["est_batch_dwell_days"] = (7.0 * cand_df["moq_units"] / cand_df["est_weekly_demand_units"]).round(1)

    OUT_CONSTRAINTS_JSON.write_text(
        json.dumps(
            {
                "metadata": {
                    "store": "Konni.39 Mini-Mart, Phuoc Long Ward, Nha Trang",
                    "currency": "VND",
                    "locked_date": "2026-12-28",
                },
                "constraints": defaults_constraints,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    cand_df.to_csv(OUT_CANDIDATES_CSV, index=False, encoding="utf-8-sig")
    return defaults_constraints, cand_df


def recover_staff_id_map(old_oct_nov: pd.DataFrame, dec_raw: pd.DataFrame) -> dict[str, str]:
    """Recover deterministic Staff_01..Staff_NN map via order_id join without storing PII."""
    clean_pairs = old_oct_nov[["order_id", "staff_name"]].drop_duplicates()
    raw_frames = []
    if OLD_RAW_OCT_NOV21.exists():
        r_old = pd.read_excel(OLD_RAW_OCT_NOV21, header=4)
        raw_frames.append(r_old[["Mã đơn hàng", "Nhân viên tạo đơn"]].dropna())
    raw_frames.append(dec_raw[["Mã đơn hàng", "Nhân viên tạo đơn"]].dropna())
    raw_pairs = pd.concat(raw_frames, ignore_index=True).drop_duplicates()
    raw_pairs["Nhân viên tạo đơn"] = raw_pairs["Nhân viên tạo đơn"].astype(str).str.strip()
    raw_pairs["Mã đơn hàng"] = raw_pairs["Mã đơn hàng"].astype(str).str.strip()

    joined = raw_pairs.merge(clean_pairs, left_on="Mã đơn hàng", right_on="order_id")
    staff_map = (
        joined[joined["staff_name"] != "Unknown"]
        .drop_duplicates("Nhân viên tạo đơn")
        .set_index("Nhân viên tạo đơn")["staff_name"]
        .to_dict()
    )

    all_dec_staff = sorted(
        s for s in dec_raw["Nhân viên tạo đơn"].dropna().astype(str).str.strip().unique()
        if s and s != "Unknown" and s not in staff_map
    )
    next_idx = len(staff_map) + 1
    for new_s in all_dec_staff:
        staff_map[new_s] = f"Staff_{next_idx:02d}"
        next_idx += 1
    staff_map["Unknown"] = "Unknown"
    return staff_map


def clean_december_rows(dec_raw: pd.DataFrame, old_oct_nov: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Clean incremental December orders using strict Oct–Nov baseline cost priors (zero leakage)."""
    staff_map = recover_staff_id_map(old_oct_nov, dec_raw)

    pii_cols = [c for c in MOD_02.PII_COLUMNS if c in dec_raw.columns]
    df = dec_raw.drop(columns=pii_cols + ["STT", "Tags"], errors="ignore").copy()
    for col in df.select_dtypes(include=["object", "string"]).columns:
        df[col] = df[col].apply(lambda x: re.sub(r"\s+", " ", x).strip() if isinstance(x, str) else x)

    df = df.drop_duplicates()
    cancelled_dec = int((df["Trạng thái đơn hàng"] == "Đã hủy").sum())
    in_progress_dec = int((df["Trạng thái đơn hàng"] == "Đang giao dịch").sum())
    df = df[df["Trạng thái đơn hàng"] == "Đã hoàn thành"].copy()
    df = df[(df["Số lượng sản phẩm"] > 0) & (df["Giá sản phẩm"] > 0) & (df["Tổng tiền"] > 0)].copy()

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
    df["order_date_str"] = df["order_datetime"].dt.strftime("%Y-%m-%d")

    # Verify seamless Nov 30 overlap before taking strictly post-2026-11-30 orders
    nov30_new_ids = set(df.loc[df["order_date_str"] == "2026-11-30", "order_id"])
    nov30_old_ids = set(old_oct_nov.loc[old_oct_nov["order_date"] == "2026-11-30", "order_id"])
    assert nov30_new_ids == nov30_old_ids, f"Nov 30 mismatch: {nov30_new_ids ^ nov30_old_ids}"

    existing_ids = set(old_oct_nov["order_id"])
    df = df[(df["order_date_str"] > "2026-11-30") & (~df["order_id"].isin(existing_ids))].copy()

    df["order_date"] = df["order_date_str"]
    df["order_hour"] = df["order_datetime"].dt.hour
    df["day_of_week"] = df["order_datetime"].dt.day_name()
    df["iso_week"] = df["order_datetime"].dt.strftime("%Y-W%V")
    df["is_weekend"] = df["order_datetime"].dt.dayofweek >= 5
    df["is_late_night"] = df["order_hour"] >= 21

    max_dt = df["order_datetime"].max()
    df["is_partial_day"] = (df["order_date"] == max_dt.strftime("%Y-%m-%d")) & (max_dt.hour < 19)

    df["unit_price_vnd"] = df["unit_price_vnd"].round(0).astype(int)
    df["quantity"] = df["quantity"].round(0).astype(int)
    df["order_total_vnd"] = df["order_total_vnd"].round(0).astype(int)

    # Exact 0-VND line-to-order revenue reconciliation
    df["line_gross_vnd"] = df["unit_price_vnd"] * df["quantity"]
    order_gross_sum = df.groupby("order_id")["line_gross_vnd"].transform("sum")
    df["line_net_vnd"] = ((df["line_gross_vnd"] / order_gross_sum) * df["order_total_vnd"]).round(0).astype(int)
    order_net_diff = df["order_total_vnd"] - df.groupby("order_id")["line_net_vnd"].transform("sum")
    largest_line_idx = df.groupby("order_id")["line_gross_vnd"].idxmax()
    df.loc[largest_line_idx, "line_net_vnd"] += order_net_diff.loc[largest_line_idx]

    df["category_en"] = df["product_name_vi"].apply(MOD_02.classify_category)
    df["sku"] = df["sku"].fillna("MISSING_SKU").astype(str).str.strip()
    df["staff_name"] = df["staff_name"].fillna("Unknown").astype(str).str.strip().map(staff_map).fillna("Unknown")

    # Anti-leakage cost lookup: match catalog first, then impute unmatched ONLY from Oct–Nov Observed ratios
    cdf = pd.read_csv(COST_PATH, encoding="utf-8-sig")
    cdf["cost_num"] = pd.to_numeric(cdf["Giá vốn"].astype(str).str.replace(",", "", regex=False), errors="coerce")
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
    miss = df["unit_cost_vnd"].isna()
    df.loc[miss, "unit_cost_vnd"] = df.loc[miss, "product_name_vi"].map(cost_by_name)

    obs_mask = df["unit_cost_vnd"].notna()
    promo_zero_mask = obs_mask & (df["unit_cost_vnd"] == 0)
    unmatched_mask = ~obs_mask

    # Learn category cost ratios strictly from Oct–Nov Observed rows (zero December leakage)
    prior_obs = old_oct_nov[
        (old_oct_nov["cost_status"] == "Observed")
        & (old_oct_nov["unit_cost_vnd"] > 0)
        & (old_oct_nov["unit_price_vnd"] >= 1000)
    ].copy()
    prior_obs["cost_ratio"] = (prior_obs["unit_cost_vnd"] / prior_obs["unit_price_vnd"]).clip(0.1, 1.0)
    cat_ratio = prior_obs.groupby("category_en")["cost_ratio"].median().to_dict()
    global_ratio = float(prior_obs["cost_ratio"].median())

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
    df["gross_margin_pct"] = ((df["line_gross_profit_vnd"] / df["line_net_vnd"]) * 100.0).round(2)

    df["product_name_vi"] = df["product_name_vi"].apply(
        lambda s: re.sub(r"\s*-\s*Phiên bản gốc$", "", str(s), flags=re.IGNORECASE).strip()
    )
    df["product_name_en"] = df["product_name_vi"].apply(translate_product_name)

    note_parsed = df["staff_note"].apply(MOD_02.classify_note)
    df["customer_segment"] = [x[0] for x in note_parsed]
    df["segment_status"] = [x[1] for x in note_parsed]

    df["order_datetime"] = df["order_datetime"].dt.strftime("%Y-%m-%d %H:%M:%S")
    ordered_cols = list(old_oct_nov.columns)
    df = df[ordered_cols].copy()

    dec_stats = {
        "dec_raw_total_rows": int(len(dec_raw)),
        "dec_cancelled_rows": cancelled_dec,
        "dec_in_progress_rows": in_progress_dec,
        "dec_appended_rows": int(len(df)),
        "dec_appended_orders": int(df["order_id"].nunique()),
        "dec_full_days": int(df.loc[~df["is_partial_day"], "order_date"].nunique()),
        "dec_partial_days": int(df.loc[df["is_partial_day"], "order_date"].nunique()),
        "dec_partial_date": str(max_dt.strftime("%Y-%m-%d")) if bool(df["is_partial_day"].any()) else None,
        "dec_cost_observed_rows": int((df["cost_status"] != "Estimated_Category_Median").sum()),
        "dec_cost_imputed_rows": int((df["cost_status"] == "Estimated_Category_Median").sum()),
    }
    return df, dec_stats


def build_orders_summary(combined: pd.DataFrame) -> pd.DataFrame:
    """Build exact order-level summary matching 0-VND line reconciliation."""
    summary = (
        combined.groupby("order_id", as_index=False, sort=False)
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
            item_lines=("sku", "count"),
            total_units=("quantity", "sum"),
            customer_segment=("customer_segment", "first"),
            segment_status=("segment_status", "first"),
            order_cost_vnd=("line_cost_vnd", "sum"),
            order_gross_profit_vnd=("line_gross_profit_vnd", "sum"),
            categories_list=("category_en", lambda s: "|".join(sorted(set(s)))),
        )
        .sort_values("order_datetime")
        .reset_index(drop=True)
    )
    return summary


def main() -> None:
    constraints, cand_df = export_part2_configs()

    existing = pd.read_csv(CLEAN_LINE_PATH, encoding="utf-8-sig")
    old_oct_nov = existing[existing["order_date"] <= "2026-11-30"].copy()
    old_oct_nov["product_name_en"] = old_oct_nov["product_name_vi"].apply(translate_product_name)

    assert len(old_oct_nov) == 4969, f"Expected 4,969 Oct-Nov rows, got {len(old_oct_nov)}"
    assert int(old_oct_nov["line_net_vnd"].sum()) == 291603389
    assert int(old_oct_nov["line_gross_profit_vnd"].sum()) == 65350201

    dec_path = next((p for p in DEC_RAW_CANDIDATES if p.exists()), None)
    if dec_path is not None:
        dec_raw = pd.read_excel(dec_path, header=4)
        dec_clean, dec_stats = clean_december_rows(dec_raw, old_oct_nov)
        combined = (
            pd.concat([old_oct_nov, dec_clean], ignore_index=True)
            .sort_values(["order_datetime", "order_id"])
            .reset_index(drop=True)
        )
    else:
        combined = existing.copy()
        dec_stats = {"note": "Raw December Excel not present; verified existing clean CSV."}

    orders_summary = build_orders_summary(combined)

    # Hard assertions: 0-VND reconciliation & 0-PII
    assert int(combined["line_net_vnd"].sum()) == int(orders_summary["order_total_vnd"].sum())
    assert ((combined["line_gross_profit_vnd"] - (combined["line_net_vnd"] - combined["line_cost_vnd"])).abs() == 0).all()
    assert set(combined["staff_name"].unique()).issubset({"Staff_01", "Staff_02", "Staff_03", "Staff_04", "Staff_05", "Unknown"})

    combined.to_csv(CLEAN_LINE_PATH, index=False, encoding="utf-8-sig")
    orders_summary.to_csv(CLEAN_ORDER_PATH, index=False, encoding="utf-8-sig")

    # Compute full-day monthly & 80-day steady-state metrics (excluding partial day 2026-12-28)
    full_df = combined[~combined["is_partial_day"]].copy()
    full_df["year_month"] = full_df["order_date"].str.slice(0, 7)
    monthly = {}
    for ym, grp in full_df.groupby("year_month"):
        days = int(grp["order_date"].nunique())
        rev = int(grp["line_net_vnd"].sum())
        cogs = int(grp["line_cost_vnd"].sum())
        gp = int(grp["line_gross_profit_vnd"].sum())
        ords = int(grp["order_id"].nunique())
        monthly[str(ym)] = {
            "full_operating_days": days,
            "orders": ords,
            "net_revenue_vnd": rev,
            "cogs_vnd": cogs,
            "gross_profit_vnd": gp,
            "gross_margin_pct": round(100.0 * gp / rev, 2),
            "daily_avg_revenue_vnd": round(rev / days, 2),
            "daily_avg_gross_profit_vnd": round(gp / days, 2),
            "scaled_30d_revenue_vnd": round(30.0 * rev / days, 2),
            "scaled_30d_gross_profit_vnd": round(30.0 * gp / days, 2),
        }

    total_full_days = int(full_df["order_date"].nunique())
    tot_rev_full = int(full_df["line_net_vnd"].sum())
    tot_gp_full = int(full_df["line_gross_profit_vnd"].sum())

    fixed_cfg = json.loads((PROJECT_ROOT / "data" / "fixed_costs_config.json").read_text(encoding="utf-8"))
    f_scenarios = fixed_cfg["monthly_fixed_cost_scenarios_vnd"]["scenarios"]

    summary_payload = {
        "dataset_overview": {
            "all_rows_incl_partial": int(len(combined)),
            "all_orders_incl_partial": int(len(orders_summary)),
            "all_net_revenue_incl_partial_vnd": int(combined["line_net_vnd"].sum()),
            "all_gross_profit_incl_partial_vnd": int(combined["line_gross_profit_vnd"].sum()),
            "full_operating_days_count": total_full_days,
            "full_days_date_range": f"{full_df['order_date'].min()} to {full_df['order_date'].max()}",
            "full_days_rows": int(len(full_df)),
            "full_days_orders": int(full_df["order_id"].nunique()),
            "full_days_net_revenue_vnd": tot_rev_full,
            "full_days_cogs_vnd": int(full_df["line_cost_vnd"].sum()),
            "full_days_gross_profit_vnd": tot_gp_full,
            "full_days_gross_margin_pct": round(100.0 * tot_gp_full / tot_rev_full, 2),
            "steady_state_30d_from_80d_revenue_vnd": round(30.0 * tot_rev_full / total_full_days, 2),
            "steady_state_30d_from_80d_gross_profit_vnd": round(30.0 * tot_gp_full / total_full_days, 2),
        },
        "december_merge_audit": dec_stats,
        "monthly_full_days_breakdown": monthly,
        "fixed_cost_hurdles_30d_vnd": {
            "cash_fixed_cost_30d_vnd": int(f_scenarios["cash_steady_state_30d"]["total_F_vnd"]),
            "econ_low_10m_30d_vnd": int(f_scenarios["economic_low_opp_rent_10m"]["total_F_vnd"]),
            "econ_mid_12_5m_30d_vnd": int(f_scenarios["economic_mid_opp_rent_12_5m"]["total_F_vnd"]),
            "econ_high_15m_30d_vnd": int(f_scenarios["economic_high_opp_rent_15m"]["total_F_vnd"]),
            "pos_software_fee_A_vnd": 0,
        },
        "candidate_batch_total_moq_capital_vnd": int(cand_df["min_batch_capital_vnd"].sum()),
        "trial_budget_cap_vnd": int(constraints["MAX_TRIAL_BUDGET_VND"]["value"]),
    }
    OUT_POS_SUMMARY_JSON.write_text(json.dumps(summary_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary_payload, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
