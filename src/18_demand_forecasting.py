"""Zero-leakage Top-20 Weekly Demand Forecasting & Table 3A 4-Way Benchmark.

Implements all quantitative & anti-leakage guardrails:
1. Excludes partial export days (`is_partial_day == True`), `MISSING_SKU` lines,
   and incomplete edge ISO weeks (`n_operating_days < 7`, e.g. W41 & W53).
2. Splits complete 7-day Mon-Sun weeks chronologically FIRST:
   - Train weeks: first 8 complete weeks (`2026-W42`..`2026-W49`, Oct 12 - Dec 6)
   - Out-of-Time Test weeks: last 3 complete weeks (`2026-W50`..`2026-W52`, Dec 7 - Dec 27)
3. Selects Top-20 SKUs strictly on Train weeks by `SUM(quantity)` grouped by `sku`.
4. Reindexes onto the complete Cartesian grid (`20 Train SKUs x 11 complete weeks`,
   `fill_value=0`) BEFORE computing `lag_1w_qty`, `lag_2w_qty`, and `rolling_2w_median_qty`.
5. Replaces raw barcode IDs with frozen Train-only scale features (`sku_train_median_qty`,
   `sku_train_iqr_qty` + one-hot `category_en`) and fits a readable L1 Regression Tree
   (`DecisionTreeRegressor(criterion="absolute_error", max_depth=3, min_samples_leaf=10, random_state=42)`).
6. Evaluates 4 forecasters (Table 3A) reporting Global WAPE, MAE, RMSE, and strictly
   separating P&L stockout margin loss (flow) from balance-sheet overstock working capital (stock).
"""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.tree import DecisionTreeRegressor, export_text

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CLEAN_PATH = PROJECT_ROOT / "data" / "clean" / "sapo_clean.csv"
MODELS_DIR = PROJECT_ROOT / "models"
TREE_JOBLIB_PATH = MODELS_DIR / "top20_demand_tree.joblib"
TREE_RULES_TXT = MODELS_DIR / "top20_demand_tree_rules.txt"
PANEL_CSV_PATH = MODELS_DIR / "top20_weekly_demand_panel.csv"
BENCHMARK_CSV_PATH = MODELS_DIR / "table3a_demand_forecast_benchmark.csv"
NEXT_WEEK_CSV_PATH = MODELS_DIR / "top20_next_week_order_plan.csv"
SUMMARY_JSON_PATH = MODELS_DIR / "demand_forecast_summary.json"

# Calendar holiday / event weeks known ex-ante (Oct 20 Women's Day, Nov 20 Teachers' Day, Dec 24-25 Christmas)
EXOGENOUS_HOLIDAY_WEEKS = {"2026-W43", "2026-W47", "2026-W52"}
N_TEST_WEEKS = 3


def evaluate_forecaster(
    name: str,
    y_true: np.ndarray,
    y_pred_raw: np.ndarray,
    unit_margin: np.ndarray,
    unit_cost: np.ndarray,
) -> dict[str, object]:
    """Compute statistical error & separated P&L flow vs. balance-sheet stock metrics."""
    y_pred = np.maximum(0.0, np.round(y_pred_raw, 0))
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    denom = float(np.sum(y_true))
    global_wape_pct = float(100.0 * np.sum(np.abs(y_true - y_pred)) / denom) if denom > 0 else 0.0

    under_units = np.maximum(0.0, y_true - y_pred)
    over_units = np.maximum(0.0, y_pred - y_true)

    stockout_sku_weeks = int(np.sum(under_units > 0))
    total_under_units = int(np.sum(under_units))
    total_over_units = int(np.sum(over_units))

    # P&L flow metric (upper-bound lost gross margin assuming zero in-store substitution)
    upper_bound_stockout_margin_loss_vnd = int(np.round(np.sum(under_units * unit_margin)))
    # Balance-sheet stock metric (recoverable working capital tied up in unsold shelf stock)
    overstock_working_capital_tied_vnd = int(np.round(np.sum(over_units * unit_cost)))

    return {
        "forecaster_name": name,
        "test_sku_weeks_n": int(len(y_true)),
        "actual_total_units": int(denom),
        "predicted_total_units": int(np.sum(y_pred)),
        "mae_units_per_sku_week": round(mae, 2),
        "rmse_units_per_sku_week": round(rmse, 2),
        "global_wape_pct": round(global_wape_pct, 2),
        "stockout_sku_weeks": stockout_sku_weeks,
        "underforecast_units": total_under_units,
        "overforecast_units": total_over_units,
        "upper_bound_stockout_margin_loss_vnd": upper_bound_stockout_margin_loss_vnd,
        "overstock_working_capital_tied_vnd": overstock_working_capital_tied_vnd,
    }


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(CLEAN_PATH, encoding="utf-8-sig")

    # 1. Exclude partial export days and unmapped quick-entry lines
    valid = df[(~df["is_partial_day"]) & (df["sku"] != "MISSING_SKU")].copy()

    # Identify complete 7-day Mon-Sun ISO weeks across store operating days
    store_week_days = df[~df["is_partial_day"]].groupby("iso_week")["order_date"].nunique()
    complete_weeks = sorted(store_week_days[store_week_days == 7].index.tolist())
    dropped_partial_weeks = sorted(store_week_days[store_week_days < 7].index.tolist())
    assert len(complete_weeks) >= 8, f"Expected >= 8 complete weeks, found {complete_weeks}"

    train_weeks = complete_weeks[:-N_TEST_WEEKS]
    test_weeks = complete_weeks[-N_TEST_WEEKS:]

    valid_complete = valid[valid["iso_week"].isin(complete_weeks)].copy()
    train_raw = valid_complete[valid_complete["iso_week"].isin(train_weeks)].copy()

    # 2. Select Top-20 SKUs STRICTLY on Train weeks by SUM(quantity) grouped by SKU
    sku_train_totals = (
        train_raw.groupby("sku", as_index=False)
        .agg(
            train_total_qty=("quantity", "sum"),
            train_total_rev_vnd=("line_net_vnd", "sum"),
            product_name_en=("product_name_en", "first"),
            category_en=("category_en", "first"),
        )
        .sort_values(["train_total_qty", "train_total_rev_vnd"], ascending=[False, False])
    )
    top20_meta = sku_train_totals.head(20).copy().reset_index(drop=True)
    top20_skus = top20_meta["sku"].tolist()

    # Compute Train-only unit economics per Top-20 SKU (strictly from Train Observed cost rows)
    train_obs_top20 = train_raw[
        (train_raw["sku"].isin(top20_skus)) & (train_raw["cost_status"] != "Estimated_Category_Median")
    ].copy()
    train_obs_top20["realized_unit_net_vnd"] = train_obs_top20["line_net_vnd"] / train_obs_top20["quantity"]
    sku_econ = (
        train_obs_top20.groupby("sku", as_index=False)
        .agg(
            train_unit_price_vnd=("realized_unit_net_vnd", "median"),
            train_unit_cost_vnd=("unit_cost_vnd", "median"),
        )
    )
    sku_econ["train_unit_margin_vnd"] = np.maximum(
        0.0, sku_econ["train_unit_price_vnd"] - sku_econ["train_unit_cost_vnd"]
    )
    top20_meta = top20_meta.merge(sku_econ, on="sku", how="left")
    top20_meta["train_unit_cost_vnd"] = top20_meta["train_unit_cost_vnd"].fillna(0.0)
    top20_meta["train_unit_margin_vnd"] = top20_meta["train_unit_margin_vnd"].fillna(0.0)

    # 3. Build complete Cartesian SKU x ISO-Week grid (fill_value=0) BEFORE computing lags
    raw_weekly = (
        valid_complete[valid_complete["sku"].isin(top20_skus)]
        .groupby(["sku", "iso_week"], as_index=False)["quantity"]
        .sum()
    )
    full_grid = pd.MultiIndex.from_product([top20_skus, complete_weeks], names=["sku", "iso_week"])
    panel = (
        raw_weekly.set_index(["sku", "iso_week"])
        .reindex(full_grid, fill_value=0)
        .reset_index()
        .rename(columns={"quantity": "actual_qty"})
    )
    panel = panel.merge(
        top20_meta[
            [
                "sku",
                "product_name_en",
                "category_en",
                "train_unit_price_vnd",
                "train_unit_cost_vnd",
                "train_unit_margin_vnd",
            ]
        ],
        on="sku",
        how="left",
    )
    panel = panel.sort_values(["sku", "iso_week"]).reset_index(drop=True)

    # Compute frozen Train-only scale features on the complete zero-padded Train weeks
    train_panel_slice = panel[panel["iso_week"].isin(train_weeks)]
    sku_scale = (
        train_panel_slice.groupby("sku")["actual_qty"]
        .agg(
            sku_train_mean_qty="mean",
            sku_train_median_qty="median",
            sku_train_iqr_qty=lambda s: float(np.percentile(s, 75) - np.percentile(s, 25)),
        )
        .reset_index()
    )
    panel = panel.merge(sku_scale, on="sku", how="left")

    # 4. Lag features computed strictly per SKU after zero-padding
    panel["lag_1w_qty"] = panel.groupby("sku")["actual_qty"].shift(1)
    panel["lag_2w_qty"] = panel.groupby("sku")["actual_qty"].shift(2)
    panel["rolling_2w_median_qty"] = (
        panel.groupby("sku")["actual_qty"]
        .transform(lambda s: s.shift(1).rolling(2).median())
    )
    panel["lag_1w_active"] = (panel["lag_1w_qty"] > 0).astype(int)
    panel["is_holiday_week"] = panel["iso_week"].isin(EXOGENOUS_HOLIDAY_WEEKS).astype(int)
    panel["split"] = np.where(panel["iso_week"].isin(train_weeks), "Train", "Test")

    # Supervised modeling rows require 2 prior lag weeks (drops first 2 warm-up weeks W42, W43 from target y)
    supervised = panel.dropna(subset=["lag_1w_qty", "rolling_2w_median_qty"]).copy()
    train_sup = supervised[supervised["split"] == "Train"].copy()
    test_sup = supervised[supervised["split"] == "Test"].copy()

    # One-hot encode category_en strictly from Train categories
    train_cats = sorted(train_sup["category_en"].unique().tolist())
    base_features = [
        "lag_1w_qty",
        "rolling_2w_median_qty",
        "sku_train_median_qty",
        "sku_train_iqr_qty",
        "lag_1w_active",
        "is_holiday_week",
    ]
    cat_cols = []
    for cat in train_cats:
        cname = "cat_" + "".join(ch if ch.isalnum() else "_" for ch in cat).strip("_").lower()
        train_sup[cname] = (train_sup["category_en"] == cat).astype(int)
        test_sup[cname] = (test_sup["category_en"] == cat).astype(int)
        panel[cname] = (panel["category_en"] == cat).astype(int)
        cat_cols.append(cname)

    feature_cols = base_features + cat_cols

    # 5. Fit readable shallow L1 Regression Tree strictly on Train
    tree = DecisionTreeRegressor(
        criterion="absolute_error",
        max_depth=3,
        min_samples_leaf=10,
        random_state=42,
    )
    tree.fit(train_sup[feature_cols], train_sup["actual_qty"])
    tree_rules_str = export_text(tree, feature_names=feature_cols, decimals=2)
    TREE_RULES_TXT.write_text(tree_rules_str, encoding="utf-8")

    joblib.dump(
        {
            "model": tree,
            "feature_cols": feature_cols,
            "train_weeks": train_weeks,
            "test_weeks": test_weeks,
            "top20_meta": top20_meta.to_dict(orient="records"),
        },
        TREE_JOBLIB_PATH,
    )

    # Generate predictions across supervised panel & out-of-time Test set
    test_sup["pred_static_train_mean"] = np.round(test_sup["sku_train_mean_qty"], 0)
    test_sup["pred_naive_lag1"] = np.round(test_sup["lag_1w_qty"], 0)
    test_sup["pred_rolling_2w_median"] = np.round(test_sup["rolling_2w_median_qty"], 0)
    test_sup["pred_shallow_tree"] = np.maximum(0.0, np.round(tree.predict(test_sup[feature_cols]), 0))

    # Map predictions back to full panel for export
    panel["pred_naive_lag1"] = np.round(panel["lag_1w_qty"], 0)
    panel["pred_rolling_2w_median"] = np.round(panel["rolling_2w_median_qty"], 0)
    valid_feat_mask = panel["lag_1w_qty"].notna() & panel["rolling_2w_median_qty"].notna()
    panel["pred_shallow_tree"] = np.nan
    panel.loc[valid_feat_mask, "pred_shallow_tree"] = np.maximum(
        0.0, np.round(tree.predict(panel.loc[valid_feat_mask, feature_cols]), 0)
    )
    panel.to_csv(PANEL_CSV_PATH, index=False, encoding="utf-8-sig")

    # 6. Table 3A — Fair 4-Way Forecaster Benchmark on identical 60 Test SKU-weeks
    y_test = test_sup["actual_qty"].to_numpy(dtype=float)
    m_test = test_sup["train_unit_margin_vnd"].to_numpy(dtype=float)
    c_test = test_sup["train_unit_cost_vnd"].to_numpy(dtype=float)

    bench_rows = [
        evaluate_forecaster("F1_Static_Train_Mean", y_test, test_sup["pred_static_train_mean"].to_numpy(), m_test, c_test),
        evaluate_forecaster("F2_Naive_Last_Week", y_test, test_sup["pred_naive_lag1"].to_numpy(), m_test, c_test),
        evaluate_forecaster("F3_Rolling_2W_Median", y_test, test_sup["pred_rolling_2w_median"].to_numpy(), m_test, c_test),
        evaluate_forecaster("F4_Shallow_L1_Decision_Tree", y_test, test_sup["pred_shallow_tree"].to_numpy(), m_test, c_test),
    ]
    bench_df = pd.DataFrame(bench_rows)
    bench_df.to_csv(BENCHMARK_CSV_PATH, index=False, encoding="utf-8-sig")

    # 7. Next-Week (`2026-W53`) Operational Reorder Proposal for Top-20 Core SKUs
    # Uses observed W52 (`last_week_qty`) and median(W52, W51) as lag inputs for W53
    w51_map = panel[panel["iso_week"] == complete_weeks[-2]].set_index("sku")["actual_qty"].to_dict()
    w52_map = panel[panel["iso_week"] == complete_weeks[-1]].set_index("sku")["actual_qty"].to_dict()

    next_rows = []
    for _, r in top20_meta.iterrows():
        sku = r["sku"]
        sc_row = sku_scale[sku_scale["sku"] == sku].iloc[0]
        q_w51 = float(w51_map.get(sku, 0.0))
        q_w52 = float(w52_map.get(sku, 0.0))
        r2_med = float(np.median([q_w51, q_w52]))
        feat_dict = {
            "lag_1w_qty": q_w52,
            "rolling_2w_median_qty": r2_med,
            "sku_train_median_qty": float(sc_row["sku_train_median_qty"]),
            "sku_train_iqr_qty": float(sc_row["sku_train_iqr_qty"]),
            "lag_1w_active": int(q_w52 > 0),
            "is_holiday_week": 1,  # W53 includes New Year's Eve Dec 31 / Jan 1
        }
        for cat, cname in zip(train_cats, cat_cols):
            feat_dict[cname] = int(r["category_en"] == cat)
        x_next = pd.DataFrame([feat_dict])[feature_cols]
        pred_tree_w53 = int(max(0, round(float(tree.predict(x_next)[0]))))
        pred_med_w53 = int(max(0, round(r2_med)))
        next_rows.append(
            {
                "sku": sku,
                "product_name_en": r["product_name_en"],
                "category_en": r["category_en"],
                "w51_actual_qty": int(q_w51),
                "w52_actual_qty": int(q_w52),
                "train_weekly_median_qty": round(float(sc_row["sku_train_median_qty"]), 1),
                "naive_w53_qty": int(q_w52),
                "rolling_2w_median_w53_qty": pred_med_w53,
                "tree_suggested_w53_qty": pred_tree_w53,
                "unit_cost_vnd": int(round(r["train_unit_cost_vnd"])),
                "unit_margin_vnd": int(round(r["train_unit_margin_vnd"])),
                "est_reorder_cash_tree_vnd": int(round(pred_tree_w53 * r["train_unit_cost_vnd"])),
            }
        )
    next_df = pd.DataFrame(next_rows)
    next_df.to_csv(NEXT_WEEK_CSV_PATH, index=False, encoding="utf-8-sig")

    zero_cells_train = int((train_panel_slice["actual_qty"] == 0).sum())
    zero_cells_test = int((test_sup["actual_qty"] == 0).sum())

    best_row = min(bench_rows, key=lambda d: float(d["global_wape_pct"]))
    summary = {
        "complete_7d_iso_weeks": complete_weeks,
        "dropped_incomplete_iso_weeks": dropped_partial_weeks,
        "train_weeks": train_weeks,
        "test_weeks": test_weeks,
        "n_top20_skus_selected_on_train": len(top20_skus),
        "supervised_train_rows": int(len(train_sup)),
        "out_of_time_test_rows": int(len(test_sup)),
        "zero_sale_cells_in_train_grid": zero_cells_train,
        "zero_sale_cells_in_test_grid": zero_cells_test,
        "zero_sale_test_share_pct": round(100.0 * zero_cells_test / len(test_sup), 2),
        "best_forecaster_by_wape": best_row["forecaster_name"],
        "table_3a_benchmark": bench_rows,
        "tree_feature_importances": {
            col: round(float(imp), 4) for col, imp in zip(feature_cols, tree.feature_importances_) if imp > 0
        },
        "tree_rules_text": tree_rules_str,
    }
    SUMMARY_JSON_PATH.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
