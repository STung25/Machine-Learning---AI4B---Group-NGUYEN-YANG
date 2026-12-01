"""Deterministic Conventional P&L and Break-Even Baseline for Konni.39 Nha Trang.

Reads observed POS transactions (data/clean/sapo_clean.csv) and anonymized
fixed-cost configuration (data/fixed_costs_config.json) to compute:
- Monthly observed revenue, COGS, contribution margin (gross profit)
- 30-day steady-state run-rate from full operating days (excluding partial day)
- Cash vs. Economic operating profit (with 10M-15M VND opportunity rent)
- Monthly and daily break-even revenue thresholds
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CLEAN_DATA_PATH = PROJECT_ROOT / "data" / "clean" / "sapo_clean.csv"
FIXED_COSTS_PATH = PROJECT_ROOT / "data" / "fixed_costs_config.json"
OUTPUT_PATH = PROJECT_ROOT / "models" / "baseline_breakeven_summary.json"


def compute_pos_metrics(df: pd.DataFrame) -> dict[str, Any]:
    """Compute observed monthly and full-day steady-state POS metrics."""
    df = df.copy()
    df["dt"] = pd.to_datetime(df["order_datetime"])
    df["ym"] = df["dt"].dt.strftime("%Y-%m")

    monthly = {}
    for ym, grp in df.groupby("ym"):
        rev = float(grp["line_net_vnd"].sum())
        cogs = float(grp["line_cost_vnd"].sum())
        gp = float(grp["line_gross_profit_vnd"].sum())
        monthly[ym] = {
            "operating_days": int(grp["order_date"].nunique()),
            "has_partial_day": bool(grp["is_partial_day"].any()),
            "orders": int(grp["order_id"].nunique()),
            "net_revenue_vnd": round(rev, 2),
            "cogs_vnd": round(cogs, 2),
            "gross_profit_vnd": round(gp, 2),
            "gross_margin_pct": round((gp / rev * 100.0) if rev > 0 else 0.0, 2),
        }

    full_df = df[~df["is_partial_day"]]
    full_days = int(full_df["order_date"].nunique())
    full_rev = float(full_df["line_net_vnd"].sum())
    full_gp = float(full_df["line_gross_profit_vnd"].sum())
    avg_margin = full_gp / full_rev if full_rev > 0 else 0.0

    daily_rev = full_rev / full_days
    daily_gp = full_gp / full_days

    return {
        "monthly_observed": monthly,
        "steady_state_30d": {
            "full_days_used": full_days,
            "avg_daily_net_revenue_vnd": round(daily_rev, 2),
            "avg_daily_gross_profit_vnd": round(daily_gp, 2),
            "avg_gross_margin_ratio": round(avg_margin, 6),
            "avg_gross_margin_pct": round(avg_margin * 100.0, 2),
            "projected_30d_net_revenue_vnd": round(daily_rev * 30.0, 2),
            "projected_30d_gross_profit_vnd": round(daily_gp * 30.0, 2),
        },
    }


def compute_breakeven_scenarios(
    pos_metrics: dict[str, Any], fixed_cfg: dict[str, Any]
) -> dict[str, Any]:
    """Compute operating profit and break-even thresholds across F scenarios."""
    avg_margin = pos_metrics["steady_state_30d"]["avg_gross_margin_ratio"]
    gp_30d = pos_metrics["steady_state_30d"]["projected_30d_gross_profit_vnd"]
    oct_gp = pos_metrics["monthly_observed"]["2026-10"]["gross_profit_vnd"]
    software_fee = float(
        fixed_cfg["monthly_fixed_cost_scenarios_vnd"]["software_subscription_A"]["amount_vnd"]
    )

    full_days = pos_metrics["steady_state_30d"]["full_days_used"]
    results = {}
    scenarios = fixed_cfg["monthly_fixed_cost_scenarios_vnd"]["scenarios"]
    for key, spec in scenarios.items():
        fixed_cost = float(spec["total_F_vnd"])
        total_fixed = fixed_cost + software_fee
        cm_used = oct_gp if "oct" in key else gp_30d
        cm_basis = "Observed Oct 2026 (23 days)" if "oct" in key else f"30-day Run-rate ({full_days} full days)"
        operating_profit = cm_used - total_fixed
        be_monthly_rev = total_fixed / avg_margin if avg_margin > 0 else 0.0
        be_daily_rev = be_monthly_rev / 30.0

        results[key] = {
            "fixed_cost_F_vnd": round(fixed_cost, 2),
            "software_cost_A_vnd": round(software_fee, 2),
            "total_fixed_F_plus_A_vnd": round(total_fixed, 2),
            "contribution_margin_used_vnd": round(cm_used, 2),
            "cm_basis": cm_basis,
            "operating_profit_vnd": round(operating_profit, 2),
            "breakeven_monthly_revenue_vnd": round(be_monthly_rev, 2),
            "breakeven_daily_revenue_vnd": round(be_daily_rev, 2),
            "note": spec.get("note", ""),
        }
    return results


def main() -> None:
    df = pd.read_csv(CLEAN_DATA_PATH)
    with FIXED_COSTS_PATH.open("r", encoding="utf-8") as f:
        fixed_cfg = json.load(f)

    pos_metrics = compute_pos_metrics(df)
    breakeven = compute_breakeven_scenarios(pos_metrics, fixed_cfg)

    output = {
        "pos_metrics": pos_metrics,
        "breakeven_scenarios": breakeven,
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"Saved {OUTPUT_PATH}")
    for k, v in breakeven.items():
        print(
            f"  {k}: F+A={v['total_fixed_F_plus_A_vnd']:,.0f} | "
            f"Profit={v['operating_profit_vnd']:+,.0f} | "
            f"BE/day={v['breakeven_daily_revenue_vnd']:,.0f}"
        )


if __name__ == "__main__":
    main()
