"""Deterministic Profit Assortment Optimizer, 6-Month Cash Ledger & Table 3B Benchmark.

Implements the complete bounded decision engine for Konni.39 Part 2:
1. 80-Day Anti-Leakage Profit-Ranked Basket Mining (`mlxtend` FP-Growth on 75% Train,
   ranked by Train expected cross-sell gross profit, filtered by Test trigger `n >= 20`).
2. Exact binary enumeration (`2^N`) portfolio selector over candidate Russian SKUs subject to:
   - 3 distinct storage capacities (`Chilled`, `AC_Shelf`, `Dry`),
   - Maximum trial working-capital budget (`SUM(cost * MOQ) <= MAX_TRIAL_BUDGET_VND`),
   - Minimum gross margin floor (`>= 25%`), positive demand, and deterministic shelf-life
     spoilage check (`batch_dwell_days = 7 * MOQ / weekly_demand <= shelf_life_days`).
3. Exact `30/7` monthly scaling onto baseline store gross profit with zero fixed-labor
   double-counting (`STAFF_HANDLING_COST_VND = 0` since payroll is in `F_cash`).
4. 180-Day (6-Month) Physical-Inventory Cash Ledger vs. Accrual P&L simulator verifying
   the accounting conservation identity `Delta_Cash + Ending_Inventory == Accrual_Profit`
   to `0 VND` (never deducting non-cash opportunity rent from bank cash).
5. Table 3B Fair 4-Way Decision Workflow Benchmark across 7 scenarios (including deliberate
   fridge-hog, MOQ spoilage, capital crunch, and zero-demand `No-Go` failure modes) +
   `+-20%` Sensitivity Tornado anchored at `12.5M VND/mo` opportunity rent with Jaccard stability.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from mlxtend.frequent_patterns import association_rules, fpgrowth
from mlxtend.preprocessing import TransactionEncoder

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CLEAN_PATH = PROJECT_ROOT / "data" / "clean" / "sapo_clean.csv"
CONSTRAINTS_PATH = PROJECT_ROOT / "data" / "part2_store_constraints.json"
CANDIDATES_PATH = PROJECT_ROOT / "data" / "part2_candidate_skus.csv"
FIXED_COSTS_PATH = PROJECT_ROOT / "data" / "fixed_costs_config.json"
POS_SUMMARY_PATH = PROJECT_ROOT / "models" / "part2_pos_and_breakeven_summary.json"
MODELS_DIR = PROJECT_ROOT / "models"

OUT_BASKET_80D_CSV = MODELS_DIR / "part2_basket_rules_80d.csv"
OUT_PORTFOLIO_CSV = MODELS_DIR / "part2_optimal_portfolio_skus.csv"
OUT_CASH_LEDGER_CSV = MODELS_DIR / "part2_6month_cash_vs_accrual_ledger.csv"
OUT_TABLE3B_CSV = MODELS_DIR / "table3b_workflow_benchmark.csv"
OUT_SCENARIOS_CSV = MODELS_DIR / "part2_scenario_decisions.csv"
OUT_TORNADO_CSV = MODELS_DIR / "part2_sensitivity_tornado.csv"
OUT_OPTIMIZER_JSON = MODELS_DIR / "part2_assortment_optimization_summary.json"


# ── 1. 80-Day Anti-Leakage Profit-Ranked Basket Rules ─────────────────────────
def run_80d_profit_basket_mining(df_full_days: pd.DataFrame, min_trigger_n: int = 20) -> tuple[pd.DataFrame, dict]:
    """Chronological 75/25 split on 80 full days; rank rules by Train expected margin uplift."""
    df = df_full_days.copy()
    df["dt"] = pd.to_datetime(df["order_datetime"])
    order_times = (
        df.groupby("order_id", as_index=False)["dt"]
        .min()
        .sort_values(["dt", "order_id"], kind="mergesort")
        .reset_index(drop=True)
    )
    cutoff = int(len(order_times) * 0.75)
    train_ids = set(order_times.iloc[:cutoff]["order_id"])
    test_ids = set(order_times.iloc[cutoff:]["order_id"])

    train_df = df[df["order_id"].isin(train_ids) & (df["sku"] != "MISSING_SKU")].copy()
    test_df = df[df["order_id"].isin(test_ids) & (df["sku"] != "MISSING_SKU")].copy()

    # Train-only Observed unit gross margins
    obs_train = train_df[
        (train_df["cost_status"] != "Estimated_Category_Median") & (train_df["quantity"] > 0)
    ].copy()
    obs_train["unit_gp"] = obs_train["line_gross_profit_vnd"] / obs_train["quantity"]
    cat_margin = obs_train.groupby("category_en")["unit_gp"].mean().to_dict()
    sku_margin = obs_train.groupby("product_name_en")["unit_gp"].mean().to_dict()

    scopes = [
        ("All_Orders_Category", train_df, test_df, "category_en", 0.02, 0.20, cat_margin),
        (
            "Russian_Segment_Category",
            train_df[train_df["customer_segment"] == "Russian"],
            test_df[test_df["customer_segment"] == "Russian"],
            "category_en",
            0.02,
            0.20,
            cat_margin,
        ),
        ("All_Orders_SKU", train_df, test_df, "product_name_en", 0.004, 0.25, sku_margin),
    ]

    all_rules = []
    for scope_name, tr_sub, te_sub, col, min_sup, min_conf, margin_map in scopes:
        tr_baskets = [
            sorted(set(str(x).strip() for x in grp if pd.notna(x)))
            for _, grp in tr_sub.groupby("order_id")[col]
        ]
        tr_baskets = [b for b in tr_baskets if b]
        te_sets = [
            set(str(x).strip() for x in grp if pd.notna(x))
            for _, grp in te_sub.groupby("order_id")[col]
        ]
        te_sets = [b for b in te_sets if b]
        if len(tr_baskets) < 20:
            continue

        te = TransactionEncoder()
        ohe = pd.DataFrame(te.fit(tr_baskets).transform(tr_baskets), columns=te.columns_)
        freq = fpgrowth(ohe, min_support=min_sup, use_colnames=True, max_len=2)
        if freq.empty:
            continue
        rules = association_rules(freq, metric="confidence", min_threshold=min_conf)
        rules = rules[rules["lift"] >= 1.15].copy()
        if rules.empty:
            continue

        n_te = len(te_sets)
        for _, r in rules.iterrows():
            ant = frozenset(r["antecedents"])
            con = frozenset(r["consequents"])
            ant_n = sum(1 for b in te_sets if ant.issubset(b))
            con_n = sum(1 for b in te_sets if con.issubset(b))
            both_n = sum(1 for b in te_sets if ant.issubset(b) and con.issubset(b))
            te_conf = (both_n / ant_n) if ant_n > 0 else None
            te_lift = (te_conf / (con_n / n_te)) if (te_conf is not None and con_n > 0 and n_te > 0) else None

            con_margin = float(sum(margin_map.get(item, 0.0) for item in con))
            expected_cross_sell_gp = float(r["confidence"]) * con_margin
            passes_guardrail = bool(ant_n >= min_trigger_n and te_lift is not None and te_lift > 1.0)

            all_rules.append(
                {
                    "scope": scope_name,
                    "antecedent": " + ".join(sorted(ant)),
                    "consequent": " + ".join(sorted(con)),
                    "train_support": round(float(r["support"]), 4),
                    "train_confidence": round(float(r["confidence"]), 4),
                    "train_lift": round(float(r["lift"]), 4),
                    "train_consequent_unit_gp_vnd": round(con_margin, 0),
                    "train_expected_cross_sell_gp_vnd": round(expected_cross_sell_gp, 0),
                    "test_antecedent_orders": int(ant_n),
                    "test_both_orders": int(both_n),
                    "test_confidence": round(float(te_conf), 4) if te_conf is not None else None,
                    "test_lift": round(float(te_lift), 4) if te_lift is not None else None,
                    "passes_n20_holdout_guardrail": passes_guardrail,
                }
            )

    rules_df = pd.DataFrame(all_rules).sort_values(
        ["passes_n20_holdout_guardrail", "train_expected_cross_sell_gp_vnd"],
        ascending=[False, False],
    )
    rules_df.to_csv(OUT_BASKET_80D_CSV, index=False, encoding="utf-8-sig")

    validated = rules_df[rules_df["passes_n20_holdout_guardrail"]].copy()
    meta = {
        "full_day_orders_total": int(len(order_times)),
        "train_orders_75pct": int(len(train_ids)),
        "test_orders_25pct": int(len(test_ids)),
        "total_candidate_rules_mined": int(len(rules_df)),
        "validated_rules_passing_n20_and_test_lift_gt1": int(len(validated)),
        "top_validated_rules": validated.head(6).where(pd.notna(validated.head(6)), None).to_dict(orient="records"),
    }
    return rules_df, meta


# ── 2. Deterministic SKU & Portfolio Economics Evaluator ──────────────────────
def evaluate_single_sku(row: dict[str, Any], min_margin_ratio: float = 0.25) -> dict[str, Any]:
    """Deterministic unit economics, batch dwell, spoilage, and 30/7 monthly contribution."""
    cost = float(row["wholesale_cost_vnd"])
    price = float(row["retail_price_vnd"])
    moq = int(round(float(row["moq_units"])))
    shelf_days = float(row["shelf_life_days"])
    wk_qty = float(row["est_weekly_demand_units"])
    cannib = float(row["cannibalization_pct"])

    unit_gp = price - cost
    margin_ratio = (unit_gp / price) if price > 0 else -1.0
    batch_capital = int(round(cost * moq))

    if wk_qty <= 0 or price <= 0 or cost <= 0 or moq <= 0 or shelf_days <= 0:
        return {
            **row,
            "unit_gp_vnd": round(unit_gp, 2),
            "gross_margin_ratio": round(margin_ratio, 4),
            "batch_capital_vnd": batch_capital,
            "batch_dwell_days": None,
            "cycle_days": shelf_days if shelf_days > 0 else 30.0,
            "sold_units_30d": 0.0,
            "spoiled_units_30d": round((30.0 / max(shelf_days, 1.0)) * moq, 2),
            "gross_cm_before_spoilage_30d_vnd": 0.0,
            "spoilage_cost_30d_vnd": round((30.0 / max(shelf_days, 1.0)) * moq * cost, 2),
            "net_cm_30d_vnd": -round((30.0 / max(shelf_days, 1.0)) * moq * cost, 2),
            "sku_guardrail_status": "NO_GO_ZERO_DEMAND",
        }

    dwell_days = 7.0 * moq / wk_qty
    sold_30d = (30.0 / 7.0) * wk_qty
    gross_cm_after_cannib_30d = sold_30d * (1.0 - cannib) * unit_gp

    if dwell_days <= shelf_days:
        spoiled_per_batch = 0.0
        cycle_days = dwell_days
        spoilage_cost_30d = 0.0
    else:
        sellable_per_batch = (shelf_days / 7.0) * wk_qty
        spoiled_per_batch = max(0.0, moq - sellable_per_batch)
        cycle_days = shelf_days
        spoilage_cost_30d = (30.0 / shelf_days) * spoiled_per_batch * cost

    spoiled_units_30d = (30.0 / cycle_days) * spoiled_per_batch if spoiled_per_batch > 0 else 0.0
    net_cm_30d = gross_cm_after_cannib_30d - spoilage_cost_30d

    if margin_ratio < min_margin_ratio:
        status = "REJECT_LOW_MARGIN"
    elif dwell_days > shelf_days:
        status = "NO_GO_SPOILAGE_DWELL"
    elif net_cm_30d <= 0:
        status = "NO_GO_NEGATIVE_CM"
    else:
        status = "ELIGIBLE"

    return {
        **row,
        "unit_gp_vnd": round(unit_gp, 2),
        "gross_margin_ratio": round(margin_ratio, 4),
        "batch_capital_vnd": batch_capital,
        "batch_dwell_days": round(dwell_days, 2),
        "cycle_days": round(cycle_days, 2),
        "sold_units_30d": round(sold_30d, 2),
        "spoiled_units_30d": round(spoiled_units_30d, 2),
        "gross_cm_before_spoilage_30d_vnd": round(gross_cm_after_cannib_30d, 2),
        "spoilage_cost_30d_vnd": round(spoilage_cost_30d, 2),
        "net_cm_30d_vnd": round(net_cm_30d, 2),
        "sku_guardrail_status": status,
    }


def optimize_portfolio_exact(
    candidates: list[dict[str, Any]],
    caps: dict[str, int],
    max_budget_vnd: int,
    min_margin_ratio: float = 0.25,
) -> dict[str, Any]:
    """Exact binary enumeration (`2^N`) maximizing net 30-day contribution margin."""
    evaluated = [evaluate_single_sku(c, min_margin_ratio=min_margin_ratio) for c in candidates]
    eligible = [e for e in evaluated if e["sku_guardrail_status"] == "ELIGIBLE"]
    rejected = [e for e in evaluated if e["sku_guardrail_status"] != "ELIGIBLE"]

    n = len(eligible)
    best_cm = 0.0
    best_subset: list[dict[str, Any]] = []

    for mask in range(1 << n):
        sub = [eligible[i] for i in range(n) if (mask >> i) & 1]
        cap_used = sum(int(x["batch_capital_vnd"]) for x in sub)
        if cap_used > max_budget_vnd:
            continue
        chilled_n = sum(1 for x in sub if x["storage_type"] == "Chilled")
        ac_n = sum(1 for x in sub if x["storage_type"] == "AC_Shelf")
        dry_n = sum(1 for x in sub if x["storage_type"] == "Dry")
        if (
            chilled_n > caps["Chilled"]
            or ac_n > caps["AC_Shelf"]
            or dry_n > caps["Dry"]
        ):
            continue
        tot_cm = sum(float(x["net_cm_30d_vnd"]) for x in sub)
        if tot_cm > best_cm:
            best_cm = tot_cm
            best_subset = sub

    selected_ids = {x["product_id"] for x in best_subset}
    budget_excluded = [e for e in eligible if e["product_id"] not in selected_ids]

    return {
        "evaluated_all": evaluated,
        "selected": best_subset,
        "rejected_by_guardrail": rejected,
        "excluded_by_cap_or_budget": budget_excluded,
        "selected_count": len(best_subset),
        "initial_batch_capital_vnd": int(sum(int(x["batch_capital_vnd"]) for x in best_subset)),
        "slots_used": {
            "Chilled": sum(1 for x in best_subset if x["storage_type"] == "Chilled"),
            "AC_Shelf": sum(1 for x in best_subset if x["storage_type"] == "AC_Shelf"),
            "Dry": sum(1 for x in best_subset if x["storage_type"] == "Dry"),
        },
        "net_incremental_cm_30d_vnd": round(best_cm, 2),
        "spoilage_cost_30d_vnd": round(sum(float(x["spoilage_cost_30d_vnd"]) for x in best_subset), 2),
    }


# ── 3. 180-Day Physical-Inventory Cash Ledger vs. Accrual P&L Simulator ───────
def simulate_6month_cash_and_accrual(
    selected_skus: list[dict[str, Any]],
    baseline_monthly_gp_vnd: float,
    f_cash_monthly_vnd: float,
    f_econ_mid_monthly_vnd: float,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Day-by-day 180-day physical batch simulation verifying 0-VND cash-to-accrual identity."""
    # Track physical batch inventory per SKU: (units_on_hand, age_days)
    inv: dict[str, dict[str, float]] = {}
    for s in selected_skus:
        pid = str(s["product_id"])
        inv[pid] = {"units": 0.0, "age": 0.0}

    monthly_rows = []
    cum_store_cash = 0.0
    cum_trial_cash = 0.0
    cum_trial_accrual = 0.0
    int_cum_cash = 0
    int_cum_accrual = 0
    int_cum_store_cash = 0
    prev_int_end_inv = 0

    for month_idx in range(1, 7):
        m_cash_in = 0.0
        m_cash_out_orders = 0.0
        m_accrual_rev = 0.0
        m_accrual_cogs = 0.0
        m_accrual_spoilage = 0.0
        m_batches_ordered = 0

        for _day in range(1, 31):
            for s in selected_skus:
                pid = str(s["product_id"])
                cost = float(s["wholesale_cost_vnd"])
                price = float(s["retail_price_vnd"])
                cannib = float(s["cannibalization_pct"])
                # Net incremental cash price after cannibalized margin haircut
                p_eff = price - cannib * (price - cost)
                moq = float(s["moq_units"])
                shelf_life = int(round(float(s["shelf_life_days"])))
                daily_demand = float(s["est_weekly_demand_units"]) / 7.0

                state = inv[pid]
                # 1. Check expiry at start of day if batch reached shelf_life
                if state["units"] > 1e-9 and state["age"] >= shelf_life:
                    expired_u = state["units"]
                    m_accrual_spoilage += expired_u * cost
                    state["units"] = 0.0
                    state["age"] = 0.0

                # 2. Reorder discrete MOQ batch when physical stock is depleted (or < daily_demand)
                if daily_demand > 0 and state["units"] < 1e-9:
                    state["units"] += moq
                    state["age"] = 0.0
                    m_cash_out_orders += moq * cost
                    m_batches_ordered += 1

                # 3. Fulfill daily demand from physical stock
                sold_u = min(state["units"], daily_demand)
                if sold_u > 0:
                    state["units"] -= sold_u
                    m_cash_in += sold_u * p_eff
                    m_accrual_rev += sold_u * p_eff
                    m_accrual_cogs += sold_u * cost

                # If residual fractional stock is < daily_demand, top up next batch seamlessly
                rem_demand = daily_demand - sold_u
                if rem_demand > 1e-9 and daily_demand > 0:
                    # Remaining old batch was consumed; order fresh MOQ batch today
                    state["units"] = moq - rem_demand
                    state["age"] = 0.0
                    m_cash_out_orders += moq * cost
                    m_batches_ordered += 1
                    m_cash_in += rem_demand * p_eff
                    m_accrual_rev += rem_demand * p_eff
                    m_accrual_cogs += rem_demand * cost

                if state["units"] > 1e-9:
                    state["age"] += 1.0

        ending_inv_vnd = sum(
            inv[str(s["product_id"])]["units"] * float(s["wholesale_cost_vnd"])
            for s in selected_skus
        )
        m_trial_cash_net = m_cash_in - m_cash_out_orders
        m_trial_accrual_profit = m_accrual_rev - m_accrual_cogs - m_accrual_spoilage

        cum_trial_cash += m_trial_cash_net
        cum_trial_accrual += m_trial_accrual_profit

        # Store-wide monthly cash vs. economic operating profit
        # NOTE: Non-cash opportunity rent is NEVER deducted from bank cash flow!
        store_monthly_cash_net = (baseline_monthly_gp_vnd - f_cash_monthly_vnd) + m_trial_cash_net
        cum_store_cash += store_monthly_cash_net
        store_monthly_econ_profit = (baseline_monthly_gp_vnd + m_trial_accrual_profit) - f_econ_mid_monthly_vnd

        identity_diff_vnd = (cum_trial_cash + ending_inv_vnd) - cum_trial_accrual
        assert abs(identity_diff_vnd) < 1e-4, f"Accounting identity drift: {identity_diff_vnd}"

        # Exact integer-column conservation so every CSV row & cumulative total reconciles to 0 VND
        int_cash_out = int(round(m_cash_out_orders))
        int_sales_in = int(round(m_cash_in))
        int_net_cash = int_sales_in - int_cash_out
        int_end_inv = int(round(ending_inv_vnd))
        int_spoilage = int(round(m_accrual_spoilage))
        int_cogs = int_cash_out + prev_int_end_inv - int_end_inv - int_spoilage
        assert abs(int_cogs - m_accrual_cogs) <= 2, f"COGS rounding drift: {int_cogs} vs {m_accrual_cogs}"
        int_accrual_profit = int_sales_in - int_cogs - int_spoilage

        int_cum_cash += int_net_cash
        int_cum_accrual += int_accrual_profit
        prev_int_end_inv = int_end_inv
        int_identity_diff = (int_cum_cash + int_end_inv) - int_cum_accrual
        assert int_identity_diff == 0, f"Integer accounting identity drift: {int_identity_diff}"

        int_store_cash_net = int(round(baseline_monthly_gp_vnd - f_cash_monthly_vnd)) + int_net_cash
        int_cum_store_cash += int_store_cash_net
        int_store_econ_profit = int(round(baseline_monthly_gp_vnd - f_econ_mid_monthly_vnd)) + int_accrual_profit

        monthly_rows.append(
            {
                "month_number": month_idx,
                "batches_ordered_count": m_batches_ordered,
                "trial_supplier_cash_out_vnd": int_cash_out,
                "trial_sales_cash_in_net_cannib_vnd": int_sales_in,
                "trial_net_cash_flow_vnd": int_net_cash,
                "trial_accrual_cogs_vnd": int_cogs,
                "trial_accrual_spoilage_vnd": int_spoilage,
                "trial_accrual_net_profit_vnd": int_accrual_profit,
                "ending_trial_inventory_asset_vnd": int_end_inv,
                "cumulative_trial_cash_flow_vnd": int_cum_cash,
                "cumulative_trial_accrual_profit_vnd": int_cum_accrual,
                "cash_plus_inv_minus_accrual_diff_vnd": int_identity_diff,
                "store_total_monthly_cash_flow_vnd": int_store_cash_net,
                "store_cumulative_cash_balance_vnd": int_cum_store_cash,
                "store_monthly_economic_profit_mid12_5m_vnd": int_store_econ_profit,
            }
        )

    ledger_df = pd.DataFrame(monthly_rows)
    ledger_Summary = {
        "six_month_trial_net_cash_vnd": int_cum_cash,
        "six_month_ending_inventory_vnd": prev_int_end_inv,
        "six_month_trial_accrual_profit_vnd": int_cum_accrual,
        "six_month_exact_float_diff_vnd": round(float((cum_trial_cash + ending_inv_vnd) - cum_trial_accrual), 6),
        "max_cash_to_accrual_identity_diff_vnd": int(ledger_df["cash_plus_inv_minus_accrual_diff_vnd"].abs().max()),
        "month1_net_trial_cash_flow_vnd": int(ledger_df.iloc[0]["trial_net_cash_flow_vnd"]),
        "day1_upfront_batch_cash_outlay_vnd": int(sum(int(s["batch_capital_vnd"]) for s in selected_skus)),
        "six_month_store_cumulative_cash_vnd": int_cum_store_cash,
    }
    return ledger_df, ledger_Summary


# ── 4. Table 3B — Fair 4-Way Launch Decision Workflow Benchmark ───────────────
def build_7_scenario_battery(
    base_candidates: list[dict[str, Any]],
    pos_sum: dict[str, Any],
) -> list[dict[str, Any]]:
    """Construct 7 realistic scenarios + deliberate failure modes for Table 3B."""
    gp_80d_30d = float(pos_sum["dataset_overview"]["steady_state_30d_from_80d_gross_profit_vnd"])
    gp_dec_30d = float(pos_sum["monthly_full_days_breakdown"]["2026-12"]["scaled_30d_gross_profit_vnd"])
    gp_nov_30d = float(pos_sum["monthly_full_days_breakdown"]["2026-11"]["scaled_30d_gross_profit_vnd"])

    def scale_cands(d_mult: float = 1.0, c_mult: float = 1.0, extra: list[dict] | None = None) -> list[dict]:
        out = []
        for c in base_candidates:
            cp = c.copy()
            cp["est_weekly_demand_units"] = round(float(c["est_weekly_demand_units"]) * d_mult, 2)
            cp["wholesale_cost_vnd"] = int(round(float(c["wholesale_cost_vnd"]) * c_mult))
            out.append(cp)
        if extra:
            out.extend(extra)
        return out

    fridge_hog_beer = {
        "product_id": "TRAP_BEER",
        "product_name_en": "Imported Baltika Beer Case (High-Rev / 14% Thin-Margin Fridge Hog)",
        "product_name_ru": "Балтика пиво",
        "category": "Beer & Alcohol",
        "storage_type": "Chilled",
        "wholesale_cost_vnd": 43000,
        "retail_price_vnd": 50000,  # Only 14% gross margin!
        "moq_units": 24,
        "shelf_life_days": 180,
        "est_weekly_demand_units": 28.0,
        "cannibalization_pct": 0.35,  # Heavily cannibalizes existing fridge beer
        "data_status": "Injected_Failure_Test",
        "supplier_source": "Stress Test Trap A",
    }

    spoilage_trap_salami = {
        "product_id": "TRAP_SPOIL",
        "product_name_en": "Bulk Chilled Dairy Curd (40-Pack MOQ / 21-Day Expiry Spoilage Trap)",
        "product_name_ru": "Творог сырок",
        "category": "Ice Cream & Dairy",
        "storage_type": "Chilled",
        "wholesale_cost_vnd": 32000,
        "retail_price_vnd": 60000,  # Tempting 46.7% headline margin!
        "moq_units": 40,            # Dwell = 7 * 40 / 5 = 56 days > 21 days!
        "shelf_life_days": 21,
        "est_weekly_demand_units": 5.0,
        "cannibalization_pct": 0.05,
        "data_status": "Injected_Failure_Test",
        "supplier_source": "Stress Test Trap C",
    }

    return [
        {
            "scenario_id": "S1_Base_80d_Steady",
            "scenario_label": "Central Base Case (80-Day Store Run-Rate, 3.5M Cap)",
            "baseline_store_gp_30d_vnd": gp_80d_30d,
            "caps": {"Chilled": 2, "AC_Shelf": 2, "Dry": 4},
            "budget_vnd": 3500000,
            "candidates": scale_cands(1.0, 1.0),
            "is_adverse_trap": False,
        },
        {
            "scenario_id": "S2_Dec_Rainy_Trough",
            "scenario_label": "Conservative Rainy-Season Trough (Dec Run-Rate, -30% Trial Demand)",
            "baseline_store_gp_30d_vnd": gp_dec_30d,
            "caps": {"Chilled": 2, "AC_Shelf": 2, "Dry": 4},
            "budget_vnd": 3500000,
            "candidates": scale_cands(0.70, 1.05),
            "is_adverse_trap": False,
        },
        {
            "scenario_id": "S3_Peak_Winter_Inflow",
            "scenario_label": "Optimistic Peak Winter Inflow (+35% Trial Demand, Nov+15% Store GP)",
            "baseline_store_gp_30d_vnd": gp_nov_30d * 1.15,
            "caps": {"Chilled": 2, "AC_Shelf": 2, "Dry": 4},
            "budget_vnd": 3500000,
            "candidates": scale_cands(1.35, 1.0),
            "is_adverse_trap": False,
        },
        {
            "scenario_id": "S4_Fridge_Hog_Beer_Trap",
            "scenario_label": "Failure Mode A: High-Revenue / Thin-Margin (14%) Fridge Hog Injected",
            "baseline_store_gp_30d_vnd": gp_80d_30d,
            "caps": {"Chilled": 2, "AC_Shelf": 2, "Dry": 4},
            "budget_vnd": 3500000,
            "candidates": scale_cands(1.0, 1.0, extra=[fridge_hog_beer]),
            "is_adverse_trap": True,
        },
        {
            "scenario_id": "S5_Spoilage_MOQ_Trap",
            "scenario_label": "Failure Mode C: High-Margin (47%) Chilled Curd with 56d Dwell > 21d Expiry",
            "baseline_store_gp_30d_vnd": gp_80d_30d,
            "caps": {"Chilled": 2, "AC_Shelf": 2, "Dry": 4},
            "budget_vnd": 3500000,
            "candidates": scale_cands(1.0, 1.0, extra=[spoilage_trap_salami]),
            "is_adverse_trap": True,
        },
        {
            "scenario_id": "S6_Tight_1_8M_Capital_Cap",
            "scenario_label": "Failure Mode B: Tight 1.8M Working-Capital & 1-Slot Fridge Bottleneck",
            "baseline_store_gp_30d_vnd": gp_dec_30d,
            "caps": {"Chilled": 1, "AC_Shelf": 1, "Dry": 3},
            "budget_vnd": 1800000,
            "candidates": scale_cands(0.90, 1.0),
            "is_adverse_trap": True,
        },
        {
            "scenario_id": "S7_Absent_Demand_NoGo",
            "scenario_label": "Zero-Demand Stress Test (0 units/wk) -> Full No-Go",
            "baseline_store_gp_30d_vnd": gp_dec_30d,
            "caps": {"Chilled": 2, "AC_Shelf": 2, "Dry": 4},
            "budget_vnd": 3500000,
            "candidates": scale_cands(0.0, 1.10),
            "is_adverse_trap": True,
        },
    ]


def select_by_workflow(workflow_id: str, scen: dict[str, Any]) -> list[dict[str, Any]]:
    """Run one of the 4 decision workflows on identical scenario inputs."""
    cands = [evaluate_single_sku(c, min_margin_ratio=0.25) for c in scen["candidates"]]
    if workflow_id == "W1_Owner_Intuition_Top_Revenue":
        # Picks top-5 SKUs by headline weekly gross revenue (price * wk_qty, or price if qty==0)
        ranked = sorted(
            cands,
            key=lambda x: (float(x["retail_price_vnd"]) * max(float(x["est_weekly_demand_units"]), 1.0)),
            reverse=True,
        )
        return ranked[:5]

    if workflow_id == "W2_Spreadsheet_Unit_Margin_Rule":
        # Picks up to 6 SKUs with headline gross margin >= 25% & wk_qty > 0, ignoring shelf regime caps, MOQ budget & dwell spoilage
        filt = [x for x in cands if float(x["gross_margin_ratio"]) >= 0.25 and float(x["est_weekly_demand_units"]) > 0]
        ranked = sorted(filt, key=lambda x: float(x["gross_margin_ratio"]), reverse=True)
        return ranked[:6]

    if workflow_id == "W3_Unconstrained_ML_Volume_Rank":
        # Ranks by predicted weekly unit volume * headline unit GP without MOQ capital, fridge-slot, or expiry-spoilage bounds
        filt = [x for x in cands if float(x["est_weekly_demand_units"]) > 0 and float(x["unit_gp_vnd"]) > 0]
        ranked = sorted(
            filt,
            key=lambda x: float(x["est_weekly_demand_units"]) * float(x["unit_gp_vnd"]),
            reverse=True,
        )
        return ranked[:6]

    if workflow_id == "W4_Bounded_Decision_Advisor":
        res = optimize_portfolio_exact(
            scen["candidates"],
            caps=scen["caps"],
            max_budget_vnd=int(scen["budget_vnd"]),
            min_margin_ratio=0.25,
        )
        return res["selected"]

    raise ValueError(workflow_id)


def score_workflow_portfolio(selected: list[dict[str, Any]], scen: dict[str, Any]) -> dict[str, Any]:
    """Single ground-truth evaluator scoring feasibility, violations, and net 30d profit."""
    cap_used = sum(int(x["batch_capital_vnd"]) for x in selected)
    chilled_n = sum(1 for x in selected if x["storage_type"] == "Chilled")
    ac_n = sum(1 for x in selected if x["storage_type"] == "AC_Shelf")
    dry_n = sum(1 for x in selected if x["storage_type"] == "Dry")

    budget_viol = int(cap_used > int(scen["budget_vnd"]))
    shelf_viol = int(
        chilled_n > scen["caps"]["Chilled"]
        or ac_n > scen["caps"]["AC_Shelf"]
        or dry_n > scen["caps"]["Dry"]
    )
    trap_picked = int(any(str(x["product_id"]).startswith("TRAP_") or float(x["net_cm_30d_vnd"]) <= 0 for x in selected))

    feasible = (budget_viol == 0) and (shelf_viol == 0)
    net_cm_30d = float(sum(float(x["net_cm_30d_vnd"]) for x in selected))
    spoilage_30d = float(sum(float(x["spoilage_cost_30d_vnd"]) for x in selected))

    return {
        "selected_count": len(selected),
        "selected_ids": "|".join(sorted(str(x["product_id"]) for x in selected)) if selected else "NONE_NO_GO",
        "capital_used_vnd": cap_used,
        "feasible": feasible,
        "budget_violation": budget_viol,
        "shelf_violation": shelf_viol,
        "trap_or_negative_sku_picked": trap_picked,
        "net_incremental_cm_30d_vnd": round(net_cm_30d, 2),
        "spoilage_loss_30d_vnd": round(spoilage_30d, 2),
    }


def classify_launch_decision(
    baseline_store_gp_30d: float,
    net_inc_cm_30d: float,
    selected_count: int,
    f_cash: float,
    f_econ_low: float,
    f_econ_target: float,
) -> tuple[str, str]:
    """Transparent commercial Go / Conditional Pilot Go / Revise / No-Go rule (100% dynamic f-strings)."""
    fc_m = f_cash / 1e6
    fl_m = f_econ_low / 1e6
    ft_m = f_econ_target / 1e6
    opp_m = (f_econ_target - f_cash) / 1e6

    if selected_count == 0 or net_inc_cm_30d <= 0:
        return (
            "NO_GO",
            "Zero profitable SKUs pass margin, shelf-life spoilage, and budget guardrails; hold cash.",
        )
    proj_gp = baseline_store_gp_30d + net_inc_cm_30d
    if proj_gp < f_cash:
        return (
            "NO_GO",
            f"Projected store gross profit ({proj_gp/1e6:.2f}M) fails to cover {fc_m:.2f}M VND monthly cash fixed bills.",
        )
    if proj_gp >= f_econ_target:
        return (
            "CONDITIONAL_GO_PILOT",
            f"Clears both {fc_m:.2f}M cash bills and the {ft_m:.2f}M ({opp_m:.1f}M opp. rent) economic hurdle; launch 4-week capped pilot.",
        )
    if f_econ_target > f_econ_low + 1.0 and proj_gp >= f_econ_low:
        return (
            "REVISE_MARGINAL_ECON",
            f"Clears {fc_m:.2f}M cash bills and {fl_m:.2f}M (10.0M opp. rent) floor, but falls below the {ft_m:.2f}M ({opp_m:.1f}M opp. rent) target hurdle; restrict to small pilot.",
        )
    return (
        "REVISE_PILOT_ONLY",
        f"Boosts cash buffer above {fc_m:.2f}M cash bills, but projected GP ({proj_gp/1e6:.2f}M) remains below the {ft_m:.2f}M ({opp_m:.1f}M opp. rent) economic hurdle; cap exposure and pair with footfall/shift actions.",
    )


# ── 5. Sensitivity / Tornado Analysis (+-20% Around 12.5M Opportunity Rent) ───
def run_sensitivity_tornado(
    base_candidates: list[dict[str, Any]],
    base_selected: list[dict[str, Any]],
    caps: dict[str, int],
    budget_vnd: int,
    base_store_gp_30d: float,
    f_cash: float,
    opp_rent_mid: float = 12500000.0,
) -> pd.DataFrame:
    """Evaluate +-20% driver shocks holding Base x* fixed AND re-optimizing for Jaccard overlap."""
    base_ids = {str(x["product_id"]) for x in base_selected}
    base_f_econ = f_cash + opp_rent_mid
    base_econ_profit = (
        base_store_gp_30d
        + sum(float(x["net_cm_30d_vnd"]) for x in base_selected)
        - base_f_econ
    )

    drivers = [
        ("Baseline Store Footfall / Gross Profit (+-20%)", "store_gp"),
        ("Owner Premises Opportunity Rent (+-20%: 10M to 15M)", "opp_rent"),
        ("New Russian SKU Wholesale Cost (+-20%)", "wholesale_cost"),
        ("New Russian SKU Weekly Trial Demand (+-20%)", "trial_demand"),
        ("Cannibalization Rate on Existing Stock (+-20%)", "cannib"),
    ]

    rows = []
    for label, key in drivers:
        vals = {}
        jaccards = {}
        decs = {}
        for side, mult in [("minus_20pct", 0.80), ("plus_20pct", 1.20)]:
            st_gp = base_store_gp_30d * (mult if key == "store_gp" else 1.0)
            o_rent = opp_rent_mid * (mult if key == "opp_rent" else 1.0)
            f_econ = f_cash + o_rent

            # Perturb candidates
            pert_cands = []
            for c in base_candidates:
                cp = c.copy()
                if key == "wholesale_cost":
                    cp["wholesale_cost_vnd"] = int(round(float(c["wholesale_cost_vnd"]) * mult))
                elif key == "trial_demand":
                    cp["est_weekly_demand_units"] = round(float(c["est_weekly_demand_units"]) * mult, 3)
                elif key == "cannib":
                    cp["cannibalization_pct"] = min(0.95, round(float(c["cannibalization_pct"]) * mult, 4))
                pert_cands.append(cp)

            # (a) Fixed Base-Case portfolio x* impact
            pert_by_id = {
                str(c["product_id"]): evaluate_single_sku(c, min_margin_ratio=0.25)
                for c in pert_cands
            }
            fixed_cm = sum(float(pert_by_id[pid]["net_cm_30d_vnd"]) for pid in base_ids)
            fixed_econ_profit = st_gp + fixed_cm - f_econ
            vals[side] = fixed_econ_profit

            # (b) Re-optimized portfolio Jaccard stability
            reopt = optimize_portfolio_exact(pert_cands, caps=caps, max_budget_vnd=budget_vnd, min_margin_ratio=0.25)
            re_ids = {str(x["product_id"]) for x in reopt["selected"]}
            union_n = len(base_ids | re_ids)
            jacc = (len(base_ids & re_ids) / union_n) if union_n > 0 else 1.0
            jaccards[side] = round(jacc, 3)
            dec_code, _ = classify_launch_decision(
                st_gp,
                float(reopt["net_incremental_cm_30d_vnd"]),
                int(reopt["selected_count"]),
                f_cash,
                f_cash + 10000000.0,
                f_econ,
            )
            decs[side] = dec_code

        swing = abs(vals["plus_20pct"] - vals["minus_20pct"])
        rows.append(
            {
                "driver_name": label,
                "driver_key": key,
                "base_economic_profit_mid12_5m_vnd": int(round(base_econ_profit)),
                "econ_profit_at_minus_20pct_vnd": int(round(vals["minus_20pct"])),
                "econ_profit_at_plus_20pct_vnd": int(round(vals["plus_20pct"])),
                "total_swing_vnd": int(round(swing)),
                "reopt_jaccard_minus_20pct": jaccards["minus_20pct"],
                "reopt_jaccard_plus_20pct": jaccards["plus_20pct"],
                "decision_at_minus_20pct": decs["minus_20pct"],
                "decision_at_plus_20pct": decs["plus_20pct"],
            }
        )

    tornado_df = pd.DataFrame(rows).sort_values("total_swing_vnd", ascending=False).reset_index(drop=True)
    return tornado_df


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(CLEAN_PATH, encoding="utf-8-sig")
    df_full = df[~df["is_partial_day"]].copy()

    constraints_cfg = json.loads(CONSTRAINTS_PATH.read_text(encoding="utf-8"))["constraints"]
    cand_df = pd.read_csv(CANDIDATES_PATH, encoding="utf-8-sig")
    pos_sum = json.loads(POS_SUMMARY_PATH.read_text(encoding="utf-8"))
    fixed_cfg = json.loads(FIXED_COSTS_PATH.read_text(encoding="utf-8"))
    f_scen = fixed_cfg["monthly_fixed_cost_scenarios_vnd"]["scenarios"]

    f_cash = float(f_scen["cash_steady_state_30d"]["total_F_vnd"])
    f_econ_low = float(f_scen["economic_low_opp_rent_10m"]["total_F_vnd"])
    f_econ_mid = float(f_scen["economic_mid_opp_rent_12_5m"]["total_F_vnd"])
    f_econ_high = float(f_scen["economic_high_opp_rent_15m"]["total_F_vnd"])

    caps = {
        "Chilled": int(constraints_cfg["CAP_FRIDGE_SLOTS"]["value"]),
        "AC_Shelf": int(constraints_cfg["CAP_AC_SLOTS"]["value"]),
        "Dry": int(constraints_cfg["CAP_DRY_SLOTS"]["value"]),
    }
    max_budget = int(constraints_cfg["MAX_TRIAL_BUDGET_VND"]["value"])
    min_margin = float(constraints_cfg["MIN_GROSS_MARGIN_PCT"]["value"])
    min_trigger_n = int(constraints_cfg["MIN_HOLDOUT_TRIGGER_N"]["value"])

    # 1. Run 80-day profit-ranked basket rules
    _, basket_meta = run_80d_profit_basket_mining(df_full, min_trigger_n=min_trigger_n)

    # 2. Optimize Base-Case candidate Russian SKU portfolio
    base_candidates = cand_df.to_dict(orient="records")
    base_opt = optimize_portfolio_exact(base_candidates, caps=caps, max_budget_vnd=max_budget, min_margin_ratio=min_margin)

    eval_df = pd.DataFrame(base_opt["evaluated_all"])
    selected_id_set = {x["product_id"] for x in base_opt["selected"]}
    eval_df["selected_in_base_portfolio"] = eval_df["product_id"].isin(selected_id_set)
    eval_df.to_csv(OUT_PORTFOLIO_CSV, index=False, encoding="utf-8-sig")

    # 3. 6-Month Cash vs. Accrual Ledger (evaluated on 80-day steady-state GP AND Dec trough GP)
    gp_80d_30d = float(pos_sum["dataset_overview"]["steady_state_30d_from_80d_gross_profit_vnd"])
    gp_dec_30d = float(pos_sum["monthly_full_days_breakdown"]["2026-12"]["scaled_30d_gross_profit_vnd"])

    ledger_df, ledger_summary = simulate_6month_cash_and_accrual(
        base_opt["selected"],
        baseline_monthly_gp_vnd=gp_80d_30d,
        f_cash_monthly_vnd=f_cash,
        f_econ_mid_monthly_vnd=f_econ_mid,
    )
    ledger_df.to_csv(OUT_CASH_LEDGER_CSV, index=False, encoding="utf-8-sig")

    # 4. Table 3B — Fair 4-Way Decision Workflow Benchmark across 7 Scenarios
    scenarios = build_7_scenario_battery(base_candidates, pos_sum)
    workflows = [
        ("W1_Owner_Intuition_Top_Revenue", "W1: Owner Intuition (Top Headline Revenue)"),
        ("W2_Spreadsheet_Unit_Margin_Rule", "W2: Spreadsheet Rule (Margin >= 25%, No Shelf/MOQ/Dwell Bounds)"),
        ("W3_Unconstrained_ML_Volume_Rank", "W3: Unconstrained ML Volume x Margin Rank"),
        ("W4_Bounded_Decision_Advisor", "W4: Proposed Offline Bounded Decision Advisor"),
    ]

    wf_agg_rows = []
    advisor_scenario_rows = []

    for wf_id, wf_label in workflows:
        sc_scores = []
        for sc in scenarios:
            sel = select_by_workflow(wf_id, sc)
            scored = score_workflow_portfolio(sel, sc)
            sc_scores.append((sc, scored))

            if wf_id == "W4_Bounded_Decision_Advisor":
                dec_code, dec_reason = classify_launch_decision(
                    float(sc["baseline_store_gp_30d_vnd"]),
                    float(scored["net_incremental_cm_30d_vnd"]),
                    int(scored["selected_count"]),
                    f_cash,
                    f_econ_low,
                    f_econ_mid,
                )
                proj_gp = float(sc["baseline_store_gp_30d_vnd"]) + float(scored["net_incremental_cm_30d_vnd"])
                advisor_scenario_rows.append(
                    {
                        "scenario_id": sc["scenario_id"],
                        "scenario_label": sc["scenario_label"],
                        "selected_count": scored["selected_count"],
                        "selected_skus": scored["selected_ids"],
                        "batch_capital_used_vnd": scored["capital_used_vnd"],
                        "budget_cap_vnd": sc["budget_vnd"],
                        "baseline_store_gp_30d_vnd": int(round(sc["baseline_store_gp_30d_vnd"])),
                        "net_incremental_cm_30d_vnd": int(round(scored["net_incremental_cm_30d_vnd"])),
                        "projected_store_gp_30d_vnd": int(round(proj_gp)),
                        "cash_operating_profit_30d_vnd": int(round(proj_gp - f_cash)),
                        "econ_operating_profit_mid12_5m_vnd": int(round(proj_gp - f_econ_mid)),
                        "econ_operating_profit_high15m_vnd": int(round(proj_gp - f_econ_high)),
                        "advisor_decision": dec_code,
                        "decision_rationale": dec_reason,
                    }
                )

        n_scen = len(sc_scores)
        feasible_n = sum(1 for _, s in sc_scores if s["feasible"])
        total_viols = sum(s["budget_violation"] + s["shelf_violation"] for _, s in sc_scores)
        traps_avoided = sum(
            1 for sc, s in sc_scores if sc["is_adverse_trap"] and s["trap_or_negative_sku_picked"] == 0 and s["feasible"]
        )
        n_traps = sum(1 for sc, _ in sc_scores if sc["is_adverse_trap"])
        mean_cm_all = float(np.mean([s["net_incremental_cm_30d_vnd"] for _, s in sc_scores]))
        # Effective feasible profit (0 VND if infeasible overbooking/budget violation prevents physical execution)
        mean_cm_feasible_only = float(
            np.mean([s["net_incremental_cm_30d_vnd"] if s["feasible"] else 0.0 for _, s in sc_scores])
        )
        mean_spoilage = float(np.mean([s["spoilage_loss_30d_vnd"] for _, s in sc_scores]))

        wf_agg_rows.append(
            {
                "workflow_id": wf_id,
                "workflow_label": wf_label,
                "scenarios_tested": n_scen,
                "feasible_portfolios_count": feasible_n,
                "feasible_rate_pct": round(100.0 * feasible_n / n_scen, 1),
                "total_cap_or_budget_violations": total_viols,
                "adverse_traps_safely_handled": f"{traps_avoided}/{n_traps}",
                "mean_raw_net_cm_30d_vnd": int(round(mean_cm_all)),
                "mean_executable_net_cm_30d_vnd": int(round(mean_cm_feasible_only)),
                "mean_spoilage_loss_30d_vnd": int(round(mean_spoilage)),
                "recurring_software_api_cost_vnd": 0,
            }
        )

    table3b_df = pd.DataFrame(wf_agg_rows)
    table3b_df.to_csv(OUT_TABLE3B_CSV, index=False, encoding="utf-8-sig")

    scen_df = pd.DataFrame(advisor_scenario_rows)
    scen_df.to_csv(OUT_SCENARIOS_CSV, index=False, encoding="utf-8-sig")

    # 5. Sensitivity Tornado (+-20% around 12.5M midpoint opportunity rent)
    tornado_df = run_sensitivity_tornado(
        base_candidates=base_candidates,
        base_selected=base_opt["selected"],
        caps=caps,
        budget_vnd=max_budget,
        base_store_gp_30d=gp_80d_30d,
        f_cash=f_cash,
        opp_rent_mid=12500000.0,
    )
    tornado_df.to_csv(OUT_TORNADO_CSV, index=False, encoding="utf-8-sig")

    base_dec_80d, base_reason_80d = classify_launch_decision(
        gp_80d_30d,
        float(base_opt["net_incremental_cm_30d_vnd"]),
        int(base_opt["selected_count"]),
        f_cash,
        f_econ_low,
        f_econ_mid,
    )
    dec_trough_opt = advisor_scenario_rows[1]

    # 3-Tier Portfolio Alternatives (Brief B01 §4.2 requirement: Low-Capital Reference, Recommended Pilot, Full Unconstrained)
    alt_low = optimize_portfolio_exact(base_candidates, caps={"Chilled": 1, "AC_Shelf": 1, "Dry": 3}, max_budget_vnd=1800000, min_margin_ratio=min_margin)
    alt_full = optimize_portfolio_exact(base_candidates, caps={"Chilled": 4, "AC_Shelf": 4, "Dry": 6}, max_budget_vnd=10000000, min_margin_ratio=min_margin)
    three_alternatives = [
        {
            "option_id": "A1_Low_Capital_Reference",
            "option_label": "Option 1: Low-Capital Reference (1.80M Cap, 1 Chilled Slot)",
            "selected_count": alt_low["selected_count"],
            "selected_skus": "|".join(x["product_id"] for x in alt_low["selected"]),
            "batch_capital_vnd": alt_low["initial_batch_capital_vnd"],
            "net_cm_30d_vnd": int(round(alt_low["net_incremental_cm_30d_vnd"])),
            "fits_store_3_5m_and_shelf_bounds": True,
            "managerial_status": "Conservative Fallback",
        },
        {
            "option_id": "A2_Recommended_Bounded_Pilot",
            "option_label": "Option 2: Recommended 6-Item Trial (3.50M Cap, 2/2/4 Slots)",
            "selected_count": base_opt["selected_count"],
            "selected_skus": "|".join(x["product_id"] for x in base_opt["selected"]),
            "batch_capital_vnd": base_opt["initial_batch_capital_vnd"],
            "net_cm_30d_vnd": int(round(base_opt["net_incremental_cm_30d_vnd"])),
            "fits_store_3_5m_and_shelf_bounds": True,
            "managerial_status": "Recommended 4-Week Trial",
        },
        {
            "option_id": "A3_Full_7SKU_Expansion",
            "option_label": "Option 3: Full 7-Item Batch (Over 3.50M Budget Cap)",
            "selected_count": alt_full["selected_count"],
            "selected_skus": "|".join(x["product_id"] for x in alt_full["selected"]),
            "batch_capital_vnd": alt_full["initial_batch_capital_vnd"],
            "net_cm_30d_vnd": int(round(alt_full["net_incremental_cm_30d_vnd"])),
            "fits_store_3_5m_and_shelf_bounds": bool(alt_full["initial_batch_capital_vnd"] <= max_budget),
            "managerial_status": "Over 3.50M Cap (Defer 7th Item to Month 2)",
        },
    ]

    payload = {
        "basket_mining_80d_summary": basket_meta,
        "base_portfolio_optimization": {
            "selected_count": base_opt["selected_count"],
            "selected_skus": [
                {
                    "product_id": x["product_id"],
                    "product_name_en": x["product_name_en"],
                    "storage_type": x["storage_type"],
                    "batch_capital_vnd": x["batch_capital_vnd"],
                    "batch_dwell_days": x["batch_dwell_days"],
                    "shelf_life_days": x["shelf_life_days"],
                    "net_cm_30d_vnd": x["net_cm_30d_vnd"],
                }
                for x in base_opt["selected"]
            ],
            "excluded_by_cap_or_budget": [
                {
                    "product_id": x["product_id"],
                    "product_name_en": x["product_name_en"],
                    "storage_type": x["storage_type"],
                    "batch_capital_vnd": x["batch_capital_vnd"],
                    "net_cm_30d_vnd": x["net_cm_30d_vnd"],
                }
                for x in base_opt["excluded_by_cap_or_budget"]
            ],
            "initial_batch_capital_vnd": base_opt["initial_batch_capital_vnd"],
            "trial_budget_cap_vnd": max_budget,
            "slots_used": base_opt["slots_used"],
            "slots_cap": caps,
            "net_incremental_cm_30d_vnd": int(round(base_opt["net_incremental_cm_30d_vnd"])),
            "spoilage_cost_30d_vnd": int(round(base_opt["spoilage_cost_30d_vnd"])),
            "store_80d_base_gp_30d_vnd": int(round(gp_80d_30d)),
            "projected_80d_plus_trial_gp_30d_vnd": int(round(gp_80d_30d + base_opt["net_incremental_cm_30d_vnd"])),
            "projected_80d_econ_profit_mid12_5m_vnd": int(round(gp_80d_30d + base_opt["net_incremental_cm_30d_vnd"] - f_econ_mid)),
            "base_80d_decision": base_dec_80d,
            "base_80d_rationale": base_reason_80d,
            "december_trough_base_gp_30d_vnd": int(round(gp_dec_30d)),
            "december_trough_batch_capital_vnd": dec_trough_opt["batch_capital_used_vnd"],
            "december_trough_net_inc_cm_30d_vnd": dec_trough_opt["net_incremental_cm_30d_vnd"],
            "december_trough_decision": dec_trough_opt["advisor_decision"],
            "december_trough_projected_gp_30d_vnd": dec_trough_opt["projected_store_gp_30d_vnd"],
        },
        "three_tier_portfolio_alternatives": three_alternatives,
        "six_month_cash_vs_accrual_summary": ledger_summary,
        "table_3b_workflow_benchmark": wf_agg_rows,
        "scenario_decisions": advisor_scenario_rows,
        "sensitivity_tornado": tornado_df.to_dict(orient="records"),
    }
    OUT_OPTIMIZER_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
