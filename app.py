"""Konni.39 Nha Trang: Offline Product Selection and Weekly Order Tool.

Offline Streamlit tool for our store in Phuoc Long, Nha Trang (no paid APIs, zero customer PII):
- Uses fixed Python store formulas (`src/19_profit_assortment_optimizer.py`) and a
  5-leaf weekly regression tree (`models/top20_demand_tree.joblib`).
- Compares 3 budget options (1.80M, 3.50M, and full 7-item batch), shows market and
  competitor sources (`EVD_001` to `EVD_017`), lets the owner edit weekly order quantities,
  and saves owner decisions and notes to a local log.
"""

from __future__ import annotations

import csv
import datetime as dt
import importlib.util
import json
from pathlib import Path

import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
MODELS_DIR = PROJECT_ROOT / "models"
DATA_DIR = PROJECT_ROOT / "data"

SPEC_19 = importlib.util.spec_from_file_location(
    "opt19", PROJECT_ROOT / "src" / "19_profit_assortment_optimizer.py"
)
MOD_19 = importlib.util.module_from_spec(SPEC_19)
assert SPEC_19.loader is not None
SPEC_19.loader.exec_module(MOD_19)

AUDIT_JSONL = MODELS_DIR / "decision_audit_log.jsonl"
AUDIT_CSV = MODELS_DIR / "decision_audit_log.csv"


def ensure_seed_audit_log(pos_sum: dict, opt_sum: dict) -> None:
    """Seed two sample decision log rows if log files do not yet exist."""
    if AUDIT_JSONL.exists() and AUDIT_CSV.exists():
        return
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    base = opt_sum["base_portfolio_optimization"]
    seed_entries = [
        {
            "timestamp_utc": "2026-12-28T11:30:00Z",
            "scenario_regime": "80-Day Store Average",
            "trial_budget_cap_vnd": base["trial_budget_cap_vnd"],
            "fridge_ac_dry_caps": "2/2/4",
            "advisor_recommendation": base["base_80d_decision"],
            "selected_skus": "|".join(x["product_id"] for x in base["selected_skus"]),
            "batch_capital_used_vnd": base["initial_batch_capital_vnd"],
            "net_incremental_cm_30d_vnd": base["net_incremental_cm_30d_vnd"],
            "projected_store_gp_30d_vnd": base["projected_80d_plus_trial_gp_30d_vnd"],
            "owner_final_event": "launch_plan_approved",
            "owner_override_applied": False,
            "owner_note": "Approved 4-week Russian snack and dairy trial (3.335M VND); check actual POS sales before ordering batch 2.",
        },
        {
            "timestamp_utc": "2026-12-28T11:35:00Z",
            "scenario_regime": "Zero-Demand Stress Test (No-Go)",
            "trial_budget_cap_vnd": 3500000,
            "fridge_ac_dry_caps": "2/2/4",
            "advisor_recommendation": "NO_GO",
            "selected_skus": "NONE_NO_GO",
            "batch_capital_used_vnd": 0,
            "net_incremental_cm_30d_vnd": 0,
            "projected_store_gp_30d_vnd": int(round(pos_sum["monthly_full_days_breakdown"]["2026-12"]["scaled_30d_gross_profit_vnd"])),
            "owner_final_event": "no_go_hold_cash",
            "owner_override_applied": False,
            "owner_note": "Confirmed No-Go: 40-pack chilled curd expires in 21 days vs 56 days to sell; keep cash.",
        },
    ]
    with AUDIT_JSONL.open("w", encoding="utf-8") as fj:
        for row in seed_entries:
            fj.write(json.dumps(row, ensure_ascii=False) + "\n")
    with AUDIT_CSV.open("w", encoding="utf-8-sig", newline="") as fc:
        writer = csv.DictWriter(fc, fieldnames=list(seed_entries[0].keys()))
        writer.writeheader()
        writer.writerows(seed_entries)


def append_audit_entry(entry: dict) -> None:
    file_exists = AUDIT_CSV.exists()
    with AUDIT_JSONL.open("a", encoding="utf-8") as fj:
        fj.write(json.dumps(entry, ensure_ascii=False) + "\n")
    with AUDIT_CSV.open("a", encoding="utf-8-sig", newline="") as fc:
        writer = csv.DictWriter(fc, fieldnames=list(entry.keys()))
        if not file_exists:
            writer.writeheader()
        writer.writerow(entry)


def main() -> None:
    st.set_page_config(
        page_title="Konni.39 Nha Trang: Product & Weekly Order Tool",
        layout="wide",
    )
    st.markdown(
        """
        <style>
        [data-testid="stMetricValue"] {
            font-size: 1.38rem !important;
            white-space: normal !important;
            overflow: visible !important;
            text-overflow: clip !important;
        }
        [data-testid="stMetricDelta"] > div {
            font-size: 0.84rem !important;
            white-space: normal !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    pos_sum = json.loads((MODELS_DIR / "part2_pos_and_breakeven_summary.json").read_text(encoding="utf-8"))
    f_sum = json.loads((MODELS_DIR / "demand_forecast_summary.json").read_text(encoding="utf-8"))
    opt_sum = json.loads((MODELS_DIR / "part2_assortment_optimization_summary.json").read_text(encoding="utf-8"))
    cand_base_df = pd.read_csv(DATA_DIR / "part2_candidate_skus.csv", encoding="utf-8-sig")
    evd_df = pd.read_csv(DATA_DIR / "evidence_register.csv", encoding="utf-8-sig")
    comp_df = pd.read_csv(DATA_DIR / "competitor_matrix.csv", encoding="utf-8-sig")
    next_wk_df = pd.read_csv(MODELS_DIR / "top20_next_week_order_plan.csv", encoding="utf-8-sig")
    table3a_df = pd.read_csv(MODELS_DIR / "table3a_demand_forecast_benchmark.csv", encoding="utf-8-sig")
    table3b_df = pd.read_csv(MODELS_DIR / "table3b_workflow_benchmark.csv", encoding="utf-8-sig")
    tornado_df = pd.read_csv(MODELS_DIR / "part2_sensitivity_tornado.csv", encoding="utf-8-sig")
    basket_df = pd.read_csv(MODELS_DIR / "part2_basket_rules_80d.csv", encoding="utf-8-sig")

    ensure_seed_audit_log(pos_sum, opt_sum)

    st.title("Konni.39 Nha Trang: Product Selection and Weekly Order Tool")
    st.caption(
        "MSc AI4B (INSA Rouen & NEOMA Business School) | Group NGUYEN - YANG | "
        "All profit, shelf, and expiry checks run in fixed Python formulas. "
        "This tool only suggests options; the shop owner approves all supplier orders and shelf prices."
    )

    # Sidebar Controls
    st.sidebar.header("1. Store Sales Baseline & Limits")
    m_brk = pos_sum["monthly_full_days_breakdown"]
    regime_map = {
        f"80-Day Store Average ({pos_sum['dataset_overview']['steady_state_30d_from_80d_gross_profit_vnd']/1e6:.2f}M GP/30d)": float(
            pos_sum["dataset_overview"]["steady_state_30d_from_80d_gross_profit_vnd"]
        ),
        f"December Rainy Slowdown ({m_brk['2026-12']['scaled_30d_gross_profit_vnd']/1e6:.2f}M GP/30d)": float(
            m_brk["2026-12"]["scaled_30d_gross_profit_vnd"]
        ),
        f"November Sales Level ({m_brk['2026-11']['scaled_30d_gross_profit_vnd']/1e6:.2f}M GP/30d)": float(
            m_brk["2026-11"]["scaled_30d_gross_profit_vnd"]
        ),
        "Zero-Demand Stress Test (No-Go Check)": float(
            m_brk["2026-12"]["scaled_30d_gross_profit_vnd"]
        ),
    }
    regime_label = st.sidebar.selectbox("Store Sales Baseline", list(regime_map.keys()), index=0)
    base_store_gp = regime_map[regime_label]

    budget_cap = st.sidebar.slider("Max Cash for 1st Trial Batch (VND)", 1000000, 6000000, 3500000, step=100000)
    c_col1, c_col2, c_col3 = st.sidebar.columns(3)
    cap_fridge = c_col1.number_input("Fridge Slots", 0, 6, 2)
    cap_ac = c_col2.number_input("AC Slots", 0, 6, 2)
    cap_dry = c_col3.number_input("Dry Slots", 0, 10, 4)

    opp_rent = st.sidebar.select_slider(
        "Shop Space Opportunity Rent (VND/30d)",
        options=[10000000, 12500000, 15000000],
        value=12500000,
    )
    min_margin_pct = st.sidebar.slider("Min New-Item Gross Margin (%)", 15, 45, 25) / 100.0

    st.sidebar.header("2. Stress Tests & Bad-Item Traps")
    default_d_mult = 0.0 if "Zero-Demand" in regime_label else 1.0
    demand_mult = st.sidebar.slider("Weekly Demand Multiplier", 0.0, 1.6, default_d_mult, step=0.05)
    cost_mult = st.sidebar.slider("Wholesale Cost Multiplier", 0.80, 1.30, 1.00, step=0.05)
    inject_beer_trap = st.sidebar.checkbox("Test Trap A: Low-Margin (14%) Beer Case", value=False)
    inject_spoil_trap = st.sidebar.checkbox("Test Trap C: 40-Pack / 21d Expiry Curd", value=False)

    live_df = cand_base_df[
        [
            "product_id",
            "product_name_en",
            "storage_type",
            "wholesale_cost_vnd",
            "retail_price_vnd",
            "moq_units",
            "shelf_life_days",
            "est_weekly_demand_units",
            "cannibalization_pct",
            "data_status",
        ]
    ].copy()
    live_df["wholesale_cost_vnd"] = (live_df["wholesale_cost_vnd"] * cost_mult).round(0).astype(int)
    live_df["est_weekly_demand_units"] = (live_df["est_weekly_demand_units"] * demand_mult).round(2)

    if inject_beer_trap:
        live_df = pd.concat(
            [
                live_df,
                pd.DataFrame(
                    [
                        {
                            "product_id": "TRAP_BEER",
                            "product_name_en": "Imported Baltika Beer Case (14% Margin Fridge Hog)",
                            "storage_type": "Chilled",
                            "wholesale_cost_vnd": 43000,
                            "retail_price_vnd": 50000,
                            "moq_units": 24,
                            "shelf_life_days": 180,
                            "est_weekly_demand_units": round(28.0 * max(demand_mult, 0.1), 2) if demand_mult > 0 else 0.0,
                            "cannibalization_pct": 0.35,
                            "data_status": "Injected_Failure_Test",
                        }
                    ]
                ),
            ],
            ignore_index=True,
        )
    if inject_spoil_trap:
        live_df = pd.concat(
            [
                live_df,
                pd.DataFrame(
                    [
                        {
                            "product_id": "TRAP_SPOIL",
                            "product_name_en": "Bulk Chilled Dairy Curd (40-Pack / 21d Expiry Trap)",
                            "storage_type": "Chilled",
                            "wholesale_cost_vnd": 32000,
                            "retail_price_vnd": 60000,
                            "moq_units": 40,
                            "shelf_life_days": 21,
                            "est_weekly_demand_units": round(5.0 * max(demand_mult, 0.1), 2) if demand_mult > 0 else 0.0,
                            "cannibalization_pct": 0.05,
                            "data_status": "Injected_Failure_Test",
                        }
                    ]
                ),
            ],
            ignore_index=True,
        )

    f_cash = float(pos_sum["fixed_cost_hurdles_30d_vnd"]["cash_fixed_cost_30d_vnd"])
    f_econ_low = float(pos_sum["fixed_cost_hurdles_30d_vnd"]["econ_low_10m_30d_vnd"])
    f_econ_sel = f_cash + float(opp_rent)

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "1. New Russian Items",
            "2. Top-20 Weekly Order Plan",
            "3. 6-Month Cash & Comparisons",
            "4. Owner Sign-Off Log",
        ]
    )

    with tab1:
        st.subheader("Candidate Russian Products (Click Any Cell to Edit Price, Pack Size, or Demand)")
        edited_df = st.data_editor(live_df, num_rows="dynamic", use_container_width=True, key="cand_editor")

        caps_dict = {"Chilled": int(cap_fridge), "AC_Shelf": int(cap_ac), "Dry": int(cap_dry)}
        edited_records = edited_df.to_dict(orient="records")
        opt_res = MOD_19.optimize_portfolio_exact(
            edited_records,
            caps=caps_dict,
            max_budget_vnd=int(budget_cap),
            min_margin_ratio=float(min_margin_pct),
        )
        net_inc_cm = float(opt_res["net_incremental_cm_30d_vnd"])
        proj_gp = base_store_gp + net_inc_cm
        dec_code, dec_reason = MOD_19.classify_launch_decision(
            base_store_gp,
            net_inc_cm,
            int(opt_res["selected_count"]),
            f_cash,
            f_econ_low,
            f_econ_sel,
        )

        k1, k2, k3, k4 = st.columns(4)
        k1.metric(
            "Selected Trial Items",
            f"{opt_res['selected_count']} Items",
            f"Chilled {opt_res['slots_used']['Chilled']}/{cap_fridge} | AC {opt_res['slots_used']['AC_Shelf']}/{cap_ac} | Dry {opt_res['slots_used']['Dry']}/{cap_dry}",
        )
        k2.metric("1st Batch Cost", f"{opt_res['initial_batch_capital_vnd']:,.0f} VND", f"Budget: {budget_cap:,.0f} VND")
        k3.metric("Net 30d Extra Profit", f"+{net_inc_cm:,.0f} VND", "After Cannib. & Spoilage")
        k4.metric("Store Profit After Opp. Rent", f"{proj_gp - f_econ_sel:+,.0f} VND/30d", f"Cash Profit: {proj_gp - f_cash:+,.0f} VND")

        human_dec_map = {
            "CONDITIONAL_GO_PILOT": "Conditional Pilot Go",
            "REVISE_PILOT_ONLY": "Revise (Capped Trial Only)",
            "REVISE": "Revise Plan",
            "NO_GO": "No-Go",
        }
        dec_label = human_dec_map.get(dec_code, dec_code.replace("_", " ").title())
        dec_reason_clean = dec_reason.replace("\u2014", "-").replace("\u2013", "-")
        if dec_code == "CONDITIONAL_GO_PILOT":
            st.success(f"**Suggested Decision: {dec_label}**. {dec_reason_clean}")
        elif dec_code.startswith("REVISE"):
            st.warning(f"**Suggested Decision: {dec_label}**. {dec_reason_clean}")
        else:
            st.error(f"**Suggested Decision: {dec_label}**. {dec_reason_clean}")

        alt_low_live = MOD_19.optimize_portfolio_exact(
            edited_records, caps={"Chilled": 1, "AC_Shelf": 1, "Dry": 3}, max_budget_vnd=1800000, min_margin_ratio=float(min_margin_pct)
        )
        alt_full_live = MOD_19.optimize_portfolio_exact(
            edited_records, caps={"Chilled": 6, "AC_Shelf": 6, "Dry": 10}, max_budget_vnd=20000000, min_margin_ratio=float(min_margin_pct)
        )
        alt_compare_df = pd.DataFrame(
            [
                {
                    "Budget Option": "1. Small-Budget Option (1.80M Cap, 1 Fridge Slot)",
                    "Items Picked": alt_low_live["selected_count"],
                    "1st Batch Cost (VND)": alt_low_live["initial_batch_capital_vnd"],
                    "Net 30d Extra Profit (VND)": int(round(alt_low_live["net_incremental_cm_30d_vnd"])),
                    "Fits Current Budget & Shelves?": alt_low_live["initial_batch_capital_vnd"] <= budget_cap,
                },
                {
                    "Budget Option": f"2. Current Store Plan ({budget_cap/1e6:.2f}M Cap, {cap_fridge}/{cap_ac}/{cap_dry} Slots)",
                    "Items Picked": opt_res["selected_count"],
                    "1st Batch Cost (VND)": opt_res["initial_batch_capital_vnd"],
                    "Net 30d Extra Profit (VND)": int(round(net_inc_cm)),
                    "Fits Current Budget & Shelves?": True,
                },
                {
                    "Budget Option": "3. All Eligible Items (No Budget Limit)",
                    "Items Picked": alt_full_live["selected_count"],
                    "1st Batch Cost (VND)": alt_full_live["initial_batch_capital_vnd"],
                    "Net 30d Extra Profit (VND)": int(round(alt_full_live["net_incremental_cm_30d_vnd"])),
                    "Fits Current Budget & Shelves?": (
                        alt_full_live["initial_batch_capital_vnd"] <= budget_cap
                        and alt_full_live["slots_used"]["Chilled"] <= cap_fridge
                        and alt_full_live["slots_used"]["AC_Shelf"] <= cap_ac
                        and alt_full_live["slots_used"]["Dry"] <= cap_dry
                    ),
                },
            ]
        )
        st.subheader("Compare Three Budget Options")
        st.dataframe(alt_compare_df, use_container_width=True)

        res_df = pd.DataFrame(opt_res["evaluated_all"])
        sel_ids = {x["product_id"] for x in opt_res["selected"]}
        res_df["Portfolio_Action"] = res_df.apply(
            lambda r: "SELECTED_FOR_PILOT"
            if r["product_id"] in sel_ids
            else (
                "DROPPED_BY_BUDGET_OR_SLOTS"
                if r["sku_guardrail_status"] == "ELIGIBLE"
                else r["sku_guardrail_status"]
            ),
            axis=1,
        )
        st.subheader("Item-by-Item Check (Margin, Sell-Through Days vs. Expiry, and Net Profit)")
        st.dataframe(
            res_df[
                [
                    "product_id",
                    "product_name_en",
                    "storage_type",
                    "Portfolio_Action",
                    "batch_capital_vnd",
                    "gross_margin_ratio",
                    "batch_dwell_days",
                    "shelf_life_days",
                    "spoilage_cost_30d_vnd",
                    "net_cm_30d_vnd",
                    "data_status",
                ]
            ],
            use_container_width=True,
        )

        st.subheader("Product Categories Bought Together (80-Day POS, At Least 20 Test Receipts)")
        st.dataframe(
            basket_df[basket_df["passes_n20_holdout_guardrail"]].head(8),
            use_container_width=True,
        )

        with st.expander("View Market Sources (EVD_001 to EVD_017) and Nearby Phuoc Long Competitors"):
            st.markdown("**Nearby Phuoc Long Stores vs. Downtown Nha Trang Russian Shops (Observed)**")
            st.dataframe(comp_df, use_container_width=True)
            st.markdown("**Verified Research and Market Source List (EVD_001 to EVD_017)**")
            st.dataframe(evd_df, use_container_width=True)

    with tab2:
        st.subheader("Top-20 Core Products: Weekly Reorder Plan (Week 2026-W53)")
        c_left, c_right = st.columns([1.15, 1.0])
        with c_left:
            st.markdown("**Table 3A: Forecast Comparison on Last 3 December Weeks (n = 60 Item-Weeks)**")
            st.dataframe(table3a_df, use_container_width=True)
        with c_right:
            st.markdown("**Simple 5-Rule Decision Tree (Depth 3, Median Error)**")
            st.code(f_sum["tree_rules_text"], language="text")

        st.info(
            "Owner Check Before Ordering: POS receipts only show what sold, not whether we ran out of stock. "
            "If a popular staple (like Aquafina 500ml) shows 0 sales in Weeks 51 and 52, check the backroom stock "
            "and edit 'Owner_Final_W53_Order_Qty' in the table below."
        )
        editable_w53 = next_wk_df.copy()
        editable_w53["Owner_Final_W53_Order_Qty"] = editable_w53["tree_suggested_w53_qty"]
        edited_w53 = st.data_editor(
            editable_w53,
            disabled=[c for c in editable_w53.columns if c != "Owner_Final_W53_Order_Qty"],
            use_container_width=True,
            key="w53_reorder_editor",
        )
        tot_tree_cash = int((edited_w53["tree_suggested_w53_qty"] * edited_w53["unit_cost_vnd"]).sum())
        tot_owner_cash = int((edited_w53["Owner_Final_W53_Order_Qty"] * edited_w53["unit_cost_vnd"]).sum())
        tot_owner_units = int(edited_w53["Owner_Final_W53_Order_Qty"].sum())
        r_c1, r_c2, r_c3 = st.columns(3)
        r_c1.metric("Tree Suggested Units (W53)", f"{int(edited_w53['tree_suggested_w53_qty'].sum())} units")
        r_c2.metric("Owner Final Order Units", f"{tot_owner_units} units")
        r_c3.metric("Owner Final Order Cost", f"{tot_owner_cash:,.0f} VND", f"{tot_owner_cash - tot_tree_cash:+,.0f} VND vs. Tree")

    with tab3:
        st.subheader("6-Month Cash Flow vs. Accounting Profit Check")
        live_ledger_df, live_ledger_sum = MOD_19.simulate_6month_cash_and_accrual(
            opt_res["selected"],
            baseline_monthly_gp_vnd=base_store_gp,
            f_cash_monthly_vnd=f_cash,
            f_econ_mid_monthly_vnd=f_econ_sel,
        )
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("6-Month Trial Net Cash", f"{live_ledger_sum['six_month_trial_net_cash_vnd']:+,.0f} VND")
        m2.metric("Month-6 Unsold Stock Value", f"{live_ledger_sum['six_month_ending_inventory_vnd']:,.0f} VND")
        m3.metric("6-Month Accounting Profit", f"{live_ledger_sum['six_month_trial_accrual_profit_vnd']:+,.0f} VND")
        m4.metric("Cash + Stock vs. Profit Gap", f"{live_ledger_sum['max_cash_to_accrual_identity_diff_vnd']} VND")
        st.dataframe(live_ledger_df, use_container_width=True)

        b_left, b_right = st.columns(2)
        with b_left:
            st.markdown("**Table 3B: Comparing 4 Selection Methods Across 7 Scenarios**")
            st.dataframe(table3b_df, use_container_width=True)
        with b_right:
            st.markdown("**Sensitivity Check (+-20% Around 12.5M Opportunity Rent)**")
            st.dataframe(tornado_df, use_container_width=True)

    with tab4:
        st.subheader("Owner Approval and Order Change Log")
        st.info(
            "Store Rule (borrowed from GoNina bakery workflow): This app never places orders by itself "
            "or changes SAPO prices. Save your final decision and short note below."
        )
        default_evt_idx = 0 if dec_code == "CONDITIONAL_GO_PILOT" else (1 if dec_code.startswith("REVISE") else 2)
        owner_event = st.selectbox(
            "Owner Decision",
            ["launch_plan_approved", "validation_required_revise_pilot", "no_go_hold_cash"],
            index=default_evt_idx,
        )
        override_flag = st.checkbox("I manually changed the suggested items or quantities", value=False)
        owner_note = st.text_input(
            "Short Reason / Note",
            value="Approve 4-week trial batch; check actual shelf sales and expiry dates before ordering batch 2.",
        )

        selected_id_str = "|".join(sorted(sel_ids)) if sel_ids else "NONE_NO_GO"
        current_blueprint = {
            "timestamp_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "scenario_regime": regime_label,
            "trial_budget_cap_vnd": int(budget_cap),
            "fridge_ac_dry_caps": f"{cap_fridge}/{cap_ac}/{cap_dry}",
            "advisor_recommendation": dec_code,
            "selected_skus": selected_id_str,
            "batch_capital_used_vnd": int(opt_res["initial_batch_capital_vnd"]),
            "net_incremental_cm_30d_vnd": int(round(net_inc_cm)),
            "projected_store_gp_30d_vnd": int(round(proj_gp)),
            "owner_final_event": owner_event,
            "owner_override_applied": bool(override_flag),
            "owner_note": owner_note,
        }

        if st.button("Save Decision to Local Log"):
            append_audit_entry(current_blueprint)
            st.success("Saved decision to models/decision_audit_log.jsonl and models/decision_audit_log.csv.")

        st.download_button(
            label="Download Approved Trial Plan (.json)",
            data=json.dumps(current_blueprint, indent=2, ensure_ascii=False),
            file_name="konni39_approved_trial_plan.json",
            mime="application/json",
        )

        if AUDIT_CSV.exists():
            st.markdown("**Saved Owner Decision Log (`models/decision_audit_log.csv`)**")
            st.dataframe(pd.read_csv(AUDIT_CSV, encoding="utf-8-sig"), use_container_width=True)


if __name__ == "__main__":
    main()
