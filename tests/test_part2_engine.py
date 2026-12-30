"""Automated pytest verification suite for Konni.39 Part 2 deterministic engine.

Named `test_part2_engine.py` so Partner B (YANG) can commit `tests/test_guardrails.py`
independently without any Git merge conflict.
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SPEC_19 = importlib.util.spec_from_file_location(
    "opt19", PROJECT_ROOT / "src" / "19_profit_assortment_optimizer.py"
)
MOD_19 = importlib.util.module_from_spec(SPEC_19)
assert SPEC_19.loader is not None
SPEC_19.loader.exec_module(MOD_19)


def test_clean_pos_privacy_and_zero_vnd_reconciliation() -> None:
    clean_df = pd.read_csv(PROJECT_ROOT / "data" / "clean" / "sapo_clean.csv", encoding="utf-8-sig")
    orders_df = pd.read_csv(PROJECT_ROOT / "data" / "clean" / "sapo_orders_summary.csv", encoding="utf-8-sig")

    forbidden_substrings = ("phone", "email", "khach", "thoai")
    for col in clean_df.columns:
        low = col.lower()
        assert not any(sub in low for sub in forbidden_substrings), f"PII column leaked: {col}"
        if "name" in low:
            assert low in {"staff_name", "product_name_vi", "product_name_en"}

    assert clean_df["staff_name"].astype(str).apply(lambda s: bool(re.match(r"^(Staff_\d{2}|Unknown)$", s))).all()
    assert abs(int(clean_df["line_net_vnd"].sum()) - int(orders_df["order_total_vnd"].sum())) == 0
    assert ((clean_df["line_gross_profit_vnd"] - (clean_df["line_net_vnd"] - clean_df["line_cost_vnd"])).abs() == 0).all()


def test_anti_leakage_forecast_panel_integrity() -> None:
    f_sum = json.loads((PROJECT_ROOT / "models" / "demand_forecast_summary.json").read_text(encoding="utf-8"))
    panel = pd.read_csv(PROJECT_ROOT / "models" / "top20_weekly_demand_panel.csv", encoding="utf-8-sig")

    assert "2026-W41" not in f_sum["complete_7d_iso_weeks"], "Partial 3-day grand opening week must be excluded"
    assert len(f_sum["complete_7d_iso_weeks"]) == 11
    assert len(panel) == 20 * 11, "Complete zero-padded Cartesian grid must have 20 x 11 = 220 cells"
    assert set(f_sum["train_weeks"]).isdisjoint(set(f_sum["test_weeks"]))


def test_six_month_cash_to_accrual_zero_vnd_identity() -> None:
    ledger = pd.read_csv(PROJECT_ROOT / "models" / "part2_6month_cash_vs_accrual_ledger.csv", encoding="utf-8-sig")
    opt_sum = json.loads((PROJECT_ROOT / "models" / "part2_assortment_optimization_summary.json").read_text(encoding="utf-8"))
    c6 = opt_sum["six_month_cash_vs_accrual_summary"]
    assert len(ledger) == 6
    assert (ledger["cash_plus_inv_minus_accrual_diff_vnd"].abs() == 0).all()
    assert (
        ledger["cumulative_trial_cash_flow_vnd"] + ledger["ending_trial_inventory_asset_vnd"]
        == ledger["cumulative_trial_accrual_profit_vnd"]
    ).all()
    assert (
        ledger["trial_sales_cash_in_net_cannib_vnd"] - ledger["trial_accrual_cogs_vnd"] - ledger["trial_accrual_spoilage_vnd"]
        == ledger["trial_accrual_net_profit_vnd"]
    ).all()
    assert int(ledger["trial_net_cash_flow_vnd"].sum()) == int(ledger.iloc[-1]["cumulative_trial_cash_flow_vnd"]) == int(c6["six_month_trial_net_cash_vnd"])
    assert int(ledger["trial_accrual_net_profit_vnd"].sum()) == int(ledger.iloc[-1]["cumulative_trial_accrual_profit_vnd"]) == int(c6["six_month_trial_accrual_profit_vnd"])


def test_deliberate_failure_modes_and_nogo_guardrails() -> None:
    # 1. Zero demand -> NO_GO without division by zero
    zero_sku = {
        "product_id": "T0",
        "product_name_en": "Zero Demand Test",
        "storage_type": "Dry",
        "wholesale_cost_vnd": 30000,
        "retail_price_vnd": 50000,
        "moq_units": 20,
        "shelf_life_days": 90,
        "est_weekly_demand_units": 0.0,
        "cannibalization_pct": 0.05,
    }
    ev0 = MOD_19.evaluate_single_sku(zero_sku, min_margin_ratio=0.25)
    assert ev0["sku_guardrail_status"] == "NO_GO_ZERO_DEMAND"

    # 2. High-MOQ chilled item whose 56d batch dwell exceeds 21d shelf life -> NO_GO_SPOILAGE_DWELL
    spoil_sku = {
        "product_id": "T1",
        "product_name_en": "Perishable Curd Trap",
        "storage_type": "Chilled",
        "wholesale_cost_vnd": 32000,
        "retail_price_vnd": 60000,
        "moq_units": 40,
        "shelf_life_days": 21,
        "est_weekly_demand_units": 5.0,
        "cannibalization_pct": 0.05,
    }
    ev1 = MOD_19.evaluate_single_sku(spoil_sku, min_margin_ratio=0.25)
    assert ev1["sku_guardrail_status"] == "NO_GO_SPOILAGE_DWELL"

    # 3. Thin-margin (14%) beer fridge hog -> REJECT_LOW_MARGIN
    beer_sku = {
        "product_id": "T2",
        "product_name_en": "Thin Margin Beer Trap",
        "storage_type": "Chilled",
        "wholesale_cost_vnd": 43000,
        "retail_price_vnd": 50000,
        "moq_units": 24,
        "shelf_life_days": 180,
        "est_weekly_demand_units": 25.0,
        "cannibalization_pct": 0.30,
    }
    ev2 = MOD_19.evaluate_single_sku(beer_sku, min_margin_ratio=0.25)
    assert ev2["sku_guardrail_status"] == "REJECT_LOW_MARGIN"

    # 4. Portfolio optimizer rejects all traps -> 0 selected (full No-Go)
    opt = MOD_19.optimize_portfolio_exact(
        [zero_sku, spoil_sku, beer_sku],
        caps={"Chilled": 2, "AC_Shelf": 2, "Dry": 4},
        max_budget_vnd=3500000,
        min_margin_ratio=0.25,
    )
    assert opt["selected_count"] == 0
    assert opt["initial_batch_capital_vnd"] == 0


if __name__ == "__main__":
    test_clean_pos_privacy_and_zero_vnd_reconciliation()
    test_anti_leakage_forecast_panel_integrity()
    test_six_month_cash_to_accrual_zero_vnd_identity()
    test_deliberate_failure_modes_and_nogo_guardrails()
    print("ALL 4 PART 2 ENGINE GUARDRAIL TEST SUITES PASSED (0 ERRORS).")

