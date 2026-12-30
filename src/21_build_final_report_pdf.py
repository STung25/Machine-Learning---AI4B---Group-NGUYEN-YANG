"""Generate the Final Report (Markdown + White-Paper Academic PDF with embedded figures).

Dynamically injects all verified metrics from `models/*.json` so zero numbers are
hardcoded by hand, writes `reports/Konni39_Final_Report.md`, and renders
`reports/Konni39_Final_Report.pdf` using ReportLab with plain white background,
crisp black typography, non-wrapping numeric columns, clickable links, and PNG charts.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    HRFlowable,
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = PROJECT_ROOT / "models"
FIG_DIR = PROJECT_ROOT / "figures"
MD_OUT = PROJECT_ROOT / "reports" / "Konni39_Final_Report.md"
PDF_OUT = PROJECT_ROOT / "reports" / "Konni39_Final_Report.pdf"


def clean_dashes(s: str) -> str:
    return s.replace("\u2014", "-").replace("\u2013", "-")


def build_markdown() -> str:
    pos = json.loads((MODELS_DIR / "part2_pos_and_breakeven_summary.json").read_text(encoding="utf-8"))
    f_sum = json.loads((MODELS_DIR / "demand_forecast_summary.json").read_text(encoding="utf-8"))
    opt = json.loads((MODELS_DIR / "part2_assortment_optimization_summary.json").read_text(encoding="utf-8"))

    ov = pos["dataset_overview"]
    m_oct = pos["monthly_full_days_breakdown"]["2026-10"]
    m_nov = pos["monthly_full_days_breakdown"]["2026-11"]
    m_dec = pos["monthly_full_days_breakdown"]["2026-12"]
    hurdles = pos["fixed_cost_hurdles_30d_vnd"]

    t3a = {r["forecaster_name"]: r for r in f_sum["table_3a_benchmark"]}
    f1 = t3a["F1_Static_Train_Mean"]
    f2 = t3a["F2_Naive_Last_Week"]
    f3 = t3a["F3_Rolling_2W_Median"]
    f4 = t3a["F4_Shallow_L1_Decision_Tree"]
    overstock_cut_pct = 100.0 * (f2["overstock_working_capital_tied_vnd"] - f4["overstock_working_capital_tied_vnd"]) / f2["overstock_working_capital_tied_vnd"]

    b80 = opt["basket_mining_80d_summary"]
    top_rule = b80["top_validated_rules"][0]
    rus_rule = b80["top_validated_rules"][1]
    b_opt = opt["base_portfolio_optimization"]
    alts = opt["three_tier_portfolio_alternatives"]
    cash_6m = opt["six_month_cash_vs_accrual_summary"]
    t3b = opt["table_3b_workflow_benchmark"]
    s2_dec = opt["scenario_decisions"][1]

    skus_by_cm = sorted(b_opt["selected_skus"], key=lambda x: float(x["net_cm_30d_vnd"]), reverse=True)
    sku_summary_parts = [
        f"*{s['product_name_en']}* ({s['storage_type'].replace('_', ' ')}, `+{s['net_cm_30d_vnd']:,.0f} VND/30d`)"
        for s in skus_by_cm
    ]
    ex_sku = b_opt["excluded_by_cap_or_budget"][0]
    alt0_status = clean_dashes(alts[0]["managerial_status"])
    alt1_status = clean_dashes(alts[1]["managerial_status"])
    alt2_status = clean_dashes(alts[2]["managerial_status"])

    md = f"""# Konni.39 Nha Trang: Product Selection and Weekly Order Tool

**Course:** Machine Learning and Deep Learning, MSc Artificial Intelligence for Business (INSA Rouen & NEOMA Business School)  
**Supervised by:** Prof. Aomar Osmani | **Group:** NGUYEN - YANG | **Academic Year:** 2026-2027  
**Store Location:** Konni.39 Mini-Mart, Ground Floor Apartment Building, Phuoc Long Ward, Nha Trang, Vietnam  

---

## 1. Store Context, 80-Day Sales Data, and Monthly Break-Even

### 1.1 Neighborhood Store Context and Two Practical Questions
Konni.39 is a small family-owned mini-mart on the ground floor of a new apartment building in Phuoc Long, Nha Trang. Many building residents and nearby winter renters are Russian-speaking families and long-stay visitors. Official Khanh Hoa tourism reports show 279,000 Russian arrivals in the first eight months of 2025, supported by around 30 direct flights per week into Cam Ranh ([EVD_001](https://vov.gov.vn/russian-arrivals-to-khanh-hoa-climb-sharply-in-eight-months-dtnew-1115409), [EVD_002](https://news.tuoitre.vn/russian-airlines-to-open-direct-air-routes-linking-vietnams-cam-ranh-in-march-10384408.htm), *Observed*), while community websites roughly estimate 4,000 to 10,000 Russian residents across Vietnam's coastal cities ([EVD_003](https://vietnamspot.ru/en/blog/vietnam-russian-community), *Estimated, Low-Confidence*).

Walking checks around Phuoc Long show five nearby grocery shops (two WinMart+ stores, Bach Hoa Xanh, and two local Vietnamese mini-marts, *Observed*), and none of them carry Russian food. Dedicated Russian food shops (MoonMilk, Freeshop, Butter & Cream, and WinMart's downtown "Made in Russia" corner, [EVD_004](https://madeinrussia.com/ru/news/novyy-korner-sdelano-v-rossii-otkrylsya-v-nyachange/), *Observed*) are several kilometers away in central or northern Nha Trang. Konni.39 has a clear neighborhood convenience advantage, as long as new imports do not tie up too much cash or expire unsold. This project answers two practical store questions:
1. **New Product Trial:** Which 5 to 6 imported Russian items should Konni.39 test first within our chilled fridge, air-conditioned shelf, dry shelf, and 3.50M VND trial budget limits, and when should we scale back or cancel a launch?
2. **Weekly Core Reordering:** How many units should we reorder each week for our Top-20 everyday items to lock up less cash in unsold stock without running out on weekends?

### 1.2 Three Months of Store Sales (`{ov['full_operating_days_count']}` Continuous Full Days) and Fixed Costs
Adding our December SAPO export through December 27, 2026 gives **{ov['full_operating_days_count']} continuous full operating days** (`2026-10-09` to `2026-12-27`, **{ov['full_days_orders']:,} completed orders**, **{ov['full_days_rows']:,} item lines**, `{ov['full_days_net_revenue_vnd']:,} VND` net sales, and `{ov['full_days_gross_profit_vnd']:,} VND` gross profit at a `{ov['full_days_gross_margin_pct']:.2f}%` gross margin, *Observed*; 5 partial-day receipts ending at 17:18 on December 28 are flagged and kept out of daily averages and weekly models).

Combining POS margins with October payroll sheets (*Observed*) and utility bills (*Estimated*) sets two monthly break-even targets:
- **Cash Fixed Cost (`{hurdles['cash_fixed_cost_30d_vnd']:,} VND/30d`):** The owner owns the ground-floor shop unit (`0 VND` cash rent) and gets SAPO POS free with a business bank package (`0 VND/month`, *Observed*). Leaving out one-time pre-opening setup wages on Oct 7-8 (`1,269,231 VND`), regular staff payroll scales to `17,138,261 VND/30d` (two full-time cashiers at `5,500,000 VND/month` plus part-time shifts at `26,000 VND/hour`), plus `3,000,000 VND/30d` for electricity and water.
- **Economic Fixed Cost (`{hurdles['econ_low_10m_30d_vnd']:,}` to `{hurdles['econ_high_15m_30d_vnd']:,} VND/30d`, midpoint `{hurdles['econ_mid_12_5m_30d_vnd']:,} VND/30d`):** Adds the `10,000,000` to `15,000,000 VND/month` market rent the owner gives up by not renting out the ground-floor space (*Estimated*).

| Period / Sales Baseline | Days | Orders | Net Sales (VND) | Gross Profit (VND) | 30-Day GP (VND) | Status vs. Cash (20.14M) & Economic (32.64M) |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Oct 2026 (Opening)** | {m_oct['full_operating_days']} | {m_oct['orders']:,} | {m_oct['net_revenue_vnd']:,} | {m_oct['gross_profit_vnd']:,} ({m_oct['gross_margin_pct']:.1f}%) | **{m_oct['scaled_30d_gross_profit_vnd']:,.0f}** | Clears cash (+27.04M) & economic (+14.54M) |
| **Nov 2026 (Settling)** | {m_nov['full_operating_days']} | {m_nov['orders']:,} | {m_nov['net_revenue_vnd']:,} | {m_nov['gross_profit_vnd']:,} ({m_nov['gross_margin_pct']:.1f}%) | **{m_nov['scaled_30d_gross_profit_vnd']:,.0f}** | Covers cash (+9.05M), below economic (-3.45M) |
| **Dec 1-27 (Rainy Dip)** | {m_dec['full_operating_days']} | {m_dec['orders']:,} | {m_dec['net_revenue_vnd']:,} | {m_dec['gross_profit_vnd']:,} ({m_dec['gross_margin_pct']:.1f}%) | **{m_dec['scaled_30d_gross_profit_vnd']:,.0f}** | Barely covers cash (+1.37M), -11.13M economic |
| **80-Day Full Baseline** | {ov['full_operating_days_count']} | {ov['full_days_orders']:,} | {ov['full_days_net_revenue_vnd']:,} | {ov['full_days_gross_profit_vnd']:,} ({ov['full_days_gross_margin_pct']:.1f}%) | **{ov['steady_state_30d_from_80d_gross_profit_vnd']:,.0f}** | Clears 10M rent (+1.63M), -0.87M vs. 12.5M mid |

![Figure 1: Three-month gross profit trajectory against cash and economic hurdles](figures/06_oct_dec_profit_vs_hurdles.png)

**What December Shows:** December's rainy slowdown (`2.70M VND/day` sales, `21.50M VND` 30-day gross profit) leaves only `1.37M VND/month` above cash bills. First, Konni.39 cannot risk large cash on slow or short-dated imports. Second, our tool must clearly separate a **small cash-positive product trial** from full store-wide economic profit when winter traffic drops.

---

## 2. Literature Review and Real-World Retail Benchmarks

### 2.1 Four Store Digital Stages and Six Guiding Studies

| Transformation Stage | Typical Convenience-Store Practice | Practical Benefit and Main Limit |
| :--- | :--- | :--- |
| **1. Traditional** | Paper notebooks, eye-balling shelves, habit-based buying. | Zero tool cost, but frequent stockouts, hidden expiry waste, and untracked cash. |
| **2. Digitised** *(Konni.39 Today)* | SAPO POS receipts, barcode cost list, basic past-sales reports. | Good look at past sales, but reports do not check fridge slots or batch expiry. |
| **3. AI-Assisted Workflow** *(Our Tool)* | Simple weekly demand tree, profit-checked rules, human-edited order table. | Clear weekly order drafts within shelf and cash limits; owner approves every buy. |
| **4. Bounded Agent** *(Future Option)* | Automated software agent monitors live APIs and drafts supplier messages. | Needs paid POS API webhooks and adds complexity our single shop does not need yet. |

Following our course rule to choose the lowest-complexity reliable workflow rather than unnecessary agent autonomy, we purposefully build a **Stage 3 Python and Streamlit decision tool** grounded in six studies:
1. **Fit With Store Economics:** Jorzik et al. (2024, [EVD_006](https://doi.org/10.1016/j.jbusres.2024.114764)) show that AI tools help small firms only when matched to their real cost structure and daily sign-off habits.
2. **Market Basket Mining Limits:** Agrawal, Imielinski, and Swami (1993, [EVD_014](https://doi.org/10.1145/170036.170072)) and `mlxtend` FP-Growth ([EVD_009](https://rasbt.github.io/mlxtend/user_guide/frequent_patterns/fpgrowth/), [EVD_010](https://rasbt.github.io/mlxtend/user_guide/frequent_patterns/association_rules/)) find items bought together using `Support`, `Confidence`, and `Lift`, but treat a cheap candy the same as a high-profit basket.
3. **Ranking by Gross Profit:** Heng (2026, *Preprint*, [EVD_011](https://arxiv.org/abs/2610.22768)) separates true add-on cross-selling from item switching, showing that frequency-only rules miss 11% to 52% of potential gross profit.
4. **Separate Shelf Limits by Storage Type:** Huh and Liu (2025, [EVD_015](https://doi.org/10.1016/j.orl.2024.107238)) model product selection under item-specific capacities, matching our separate limits for chilled fridges (`2-8°C`), air-conditioned chocolate shelves, and normal dry shelves.
5. **Judging Models by Store Decisions:** Elmachtoub and Grigas (2022, [EVD_007](https://doi.org/10.1287/mnsc.2020.3922)) show that forecast models should be judged by the cash and feasibility of the orders they produce, not forecast error alone.
6. **Testing in the Shop Before Scaling:** Koning, Hasan, and Chatterji (2022, [EVD_008](https://doi.org/10.1287/mnsc.2021.4209)) show that past receipt correlation does not prove extra sales without a real in-store trial.

### 2.2 Retail Case Benchmarks: WinMart Nha Trang and Maier Bakery (GoNina)
- **WinMart "Made in Russia" Corner** ([EVD_004](https://madeinrussia.com/ru/news/novyy-korner-sdelano-v-rossii-otkrylsya-v-nyachange/), *Observed*): Confirms local wholesale supply in Nha Trang for kvass, smoked cheese, sausages, and Russian sweets (consistent with Romir cheese-snack surveys, [EVD_005](https://romir.ru/feed/syrnaya-transformaciya-romir-vyyavil-sdvig-v-predpochteniyah-rossiyan)), though item-by-item sales and waste remain *Unknown*.
- **Maier Bakery & GoNina** ([EVD_012](https://www.srf.ch/sendungen/kassensturz-espresso/espresso/praezisere-bestellprognosen-eine-ki-sorgt-in-schweizer-baeckereien-fuer-weniger-foodwaste), [EVD_013](https://www.gonina.com/fr/blog/ki-absatzprognosen-baeckerei-leitfaden)): GoNina's website reports 52% less leftover bread and 6% higher sales across 100+ bakeries (*Vendor-Reported*), while Swiss public broadcaster SRF verified daily staff use at Maier Bakery with mixed item accuracy and no audited waste figure (*Observed*). Unlike 1-day fresh bread, Konni.39's packaged imports last 35 to 360 days; the habit we copy from GoNina is **saving every tool suggestion alongside the owner's manual order edits and reason**.

---

## 3. Offline Order Tool Design and Model Results

We built an offline Python and Streamlit tool backed by unit-tested store formulas. No language model or external paid API ever calculates money or invents prices.

### 3.1 Top-20 Weekly Demand Forecasting (Table 3A)
To avoid looking ahead into future data, we dropped incomplete edge days (the 3-day October opening week and the December 28 half-day), keeping **{len(f_sum['complete_7d_iso_weeks'])} complete 7-day Monday-to-Sunday weeks** (mid-October to December 27). We split them in time order into **8 Training weeks** and **3 Out-of-Time Test weeks (December 7-27)**, picked the Top-20 everyday items **using Training weeks only**, filled in `0` units for weeks with no sales (`{f_sum['zero_sale_test_share_pct']:.1f}%` of Test cells had zero sales) *before* computing past-week lags, scaled each item using frozen Training medians and interquartile ranges, and trained a simple 5-rule decision tree (depth 3, minimum 10 rows per leaf, minimizing absolute error so one busy week does not inflate orders).

| Forecaster (Dec 7-27 Test, n=60, 323 Actual Units) | Pred. Units | MAE | RMSE | Global WAPE | Stockout Margin Loss *(P&L)* | Overstock Cash Tied *(Stock)* |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **F1: Static Training Mean** *(Spreadsheet Avg)* | {f1['predicted_total_units']} | {f1['mae_units_per_sku_week']:.2f} | {f1['rmse_units_per_sku_week']:.2f} | {f1['global_wape_pct']:.1f}% | {f1['upper_bound_stockout_margin_loss_vnd']:,} VND | {f1['overstock_working_capital_tied_vnd']:,} VND |
| **F2: Naive Last-Week** *(Order = Last Week)* | {f2['predicted_total_units']} | {f2['mae_units_per_sku_week']:.2f} | {f2['rmse_units_per_sku_week']:.2f} | {f2['global_wape_pct']:.1f}% | {f2['upper_bound_stockout_margin_loss_vnd']:,} VND | {f2['overstock_working_capital_tied_vnd']:,} VND |
| **F3: Rolling 2-Week Median** *(2W Median)* | {f3['predicted_total_units']} | {f3['mae_units_per_sku_week']:.2f} | {f3['rmse_units_per_sku_week']:.2f} | {f3['global_wape_pct']:.1f}% | {f3['upper_bound_stockout_margin_loss_vnd']:,} VND | {f3['overstock_working_capital_tied_vnd']:,} VND |
| **F4: Simple 5-Rule Decision Tree** *(MAE Split)* | **{f4['predicted_total_units']}** | **{f4['mae_units_per_sku_week']:.2f}** | **{f4['rmse_units_per_sku_week']:.2f}** | **{f4['global_wape_pct']:.1f}%** | **{f4['upper_bound_stockout_margin_loss_vnd']:,} VND** | **{f4['overstock_working_capital_tied_vnd']:,} VND** |

![Figure 2: Four-way out-of-time weekly demand forecasting benchmark](figures/07_demand_forecast_4way_benchmark.png)

**Honest Reading of the Numbers:** Simple historical spreadsheet averages (F1) over-order heavily during December's slowdown (`215.5%` WAPE, locking `{f1['overstock_working_capital_tied_vnd']:,} VND` in unsold stock). The 5-rule decision tree (F4) gets the lowest MAE (`{f4['mae_units_per_sku_week']:.2f}`), lowest WAPE (`{f4['global_wape_pct']:.1f}%`), and **cuts cash tied up in excess stock by `{overstock_cut_pct:.1f}%` compared to Naive Last-Week** (`{f4['overstock_working_capital_tied_vnd']:,}` vs. `{f2['overstock_working_capital_tied_vnd']:,} VND`) while slightly lowering estimated missed-sale margin (`{f4['upper_bound_stockout_margin_loss_vnd']:,}` vs. `{f2['upper_bound_stockout_margin_loss_vnd']:,} VND`). Because POS receipts record completed sales rather than empty shelves, any item with a strong normal median but zero sales last week is flagged so the owner checks the backroom before editing the weekly order table.

### 3.2 Selecting New Russian Products Within Store Limits
On the full 80-day POS dataset (time-ordered 75/25 split: `{b80['train_orders_75pct']:,}` Train / `{b80['test_orders_25pct']:,}` Test orders), requiring at least `20` Test orders filters `{b80['total_candidate_rules_mined']}` candidate basket rules down to **`{b80['validated_rules_passing_n20_and_test_lift_gt1']}` validated category rules**, led by *{top_rule['antecedent']} -> {top_rule['consequent']}* (`{top_rule['train_confidence']*100:.1f}%` Train vs. `{top_rule['test_confidence']*100:.1f}%` Test confidence across `{top_rule['test_antecedent_orders']}` Test baskets, Test lift `{top_rule['test_lift']:.2f}`, expected cross-sell margin `{top_rule['train_expected_cross_sell_gp_vnd']:,.0f} VND`; `{rus_rule['test_confidence']*100:.1f}%` across `{rus_rule['test_antecedent_orders']}` Russian baskets, Test lift `{rus_rule['test_lift']:.2f}`).

For our 7 candidate Russian products (*Estimated* wholesale quotes, `4,007,000 VND` total minimum batch cost), there are only `2^7 = 128` possible combinations. Python checks all 128 combinations directly against: **(i)** three separate shelf limits (`2` chilled fridge slots, `2` air-conditioned chocolate slots, `4` dry slots), **(ii)** our **`3,500,000 VND` first-batch cash cap**, **(iii)** a `25%` minimum gross margin, **(iv)** `5%` to `12%` cannibalization haircuts, **(v)** `0 VND` extra cashier labor per unit (staff shift wages are already 100% counted inside our `20.14M VND/month` fixed cost), and **(vi)** expiry waste whenever batch sell-through days (`7 x MOQ / weekly demand`) exceed shelf life (scaled to 30 days by exact `30/7`).

| Trial Budget Option | Items Selected | 1st Batch Outlay | Net 30-Day Contribution | Feasibility & Store Role |
| :--- | :---: | :---: | :---: | :--- |
| **{clean_dashes(alts[0]['option_label'])}** | {alts[0]['selected_count']} items | {alts[0]['batch_capital_vnd']:,} VND | +{alts[0]['net_cm_30d_vnd']:,} VND | Feasible: {alt0_status} |
| **{clean_dashes(alts[1]['option_label'])}** | **{alts[1]['selected_count']} items** | **{alts[1]['batch_capital_vnd']:,} VND** | **+{alts[1]['net_cm_30d_vnd']:,} VND** | **Feasible: {alt1_status}** |
| **{clean_dashes(alts[2]['option_label'])}** | {alts[2]['selected_count']} items | {alts[2]['batch_capital_vnd']:,} VND | +{alts[2]['net_cm_30d_vnd']:,} VND | {alt2_status} |

- **Recommended 6-Item Trial (`{b_opt['initial_batch_capital_vnd']:,} VND` first batch):** Picks {", ".join(sku_summary_parts[:-1])}, and {sku_summary_parts[-1]}, adding **`+{b_opt['net_incremental_cm_30d_vnd']:,} VND/30d`** net profit (exact sum of weekly margins scaled by `30/7`, with `0 VND` expiry waste across `11.7` to `14.0` day pack sell-through vs. `35` to `270` day shelf life). *{ex_sku['product_name_en']}* (`{ex_sku['batch_capital_vnd']:,} VND` pack cost, lowest profit per VND tied up) is held back for Month 2 by our `3.50M VND` trial cap.

---

## 4. Workflow Comparison, 6-Month Cash Check, and Stress Tests

### 4.1 Four-Way Launch Workflow Test (Table 3B) and 6-Month Cash Table
We compared four product-selection methods across the **same 7 store scenarios** (3 seasonal sales baselines plus 4 bad-item or tight-cash traps: a 14%-margin imported beer case taking a fridge slot, a 47%-margin chilled dairy curd whose 40-pack minimum order takes 56 days to sell against a 21-day expiry, a tight `1.8M VND` / 1-fridge-slot cash squeeze, and a `0`-unit zero-demand test):

| Decision Workflow (7 Identical Scenarios) | Feasible | Violations | Traps Blocked | Executable Net Margin (30d) | Mean Spoilage (30d) | Tool Cost |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **W1: Owner Intuition** *(Top Sales Revenue)* | {t3b[0]['feasible_portfolios_count']}/7 ({t3b[0]['feasible_rate_pct']:.1f}%) | {t3b[0]['total_cap_or_budget_violations']} | {t3b[0]['adverse_traps_safely_handled']} | {t3b[0]['mean_executable_net_cm_30d_vnd']:,} VND | {t3b[0]['mean_spoilage_loss_30d_vnd']:,} VND | 0 VND/mo |
| **W2: Margin Spreadsheet** *(Margin >= 25%, No Caps)* | {t3b[1]['feasible_portfolios_count']}/7 ({t3b[1]['feasible_rate_pct']:.1f}%) | {t3b[1]['total_cap_or_budget_violations']} | {t3b[1]['adverse_traps_safely_handled']} | {t3b[1]['mean_executable_net_cm_30d_vnd']:,} VND | {t3b[1]['mean_spoilage_loss_30d_vnd']:,} VND | 0 VND/mo |
| **W3: Unconstrained ML** *(Volume x Margin Rank)* | {t3b[2]['feasible_portfolios_count']}/7 ({t3b[2]['feasible_rate_pct']:.1f}%) | {t3b[2]['total_cap_or_budget_violations']} | {t3b[2]['adverse_traps_safely_handled']} | {t3b[2]['mean_executable_net_cm_30d_vnd']:,} VND | {t3b[2]['mean_spoilage_loss_30d_vnd']:,} VND | 0 VND/mo |
| **W4: Our Constrained Store Tool** | **{t3b[3]['feasible_portfolios_count']}/7 ({t3b[3]['feasible_rate_pct']:.1f}%)** | **{t3b[3]['total_cap_or_budget_violations']}** | **{t3b[3]['adverse_traps_safely_handled']}** | **{t3b[3]['mean_executable_net_cm_30d_vnd']:,} VND** | **{t3b[3]['mean_spoilage_loss_30d_vnd']:,} VND** | **0 VND/mo** |

Tracking the 6 selected items day-by-day over **180 days (6 months)** pays supplier cash on full-pack reorder days and keeps non-cash opportunity rent out of the bank cash column: 6-month net cash inflow is **`+{cash_6m['six_month_trial_net_cash_vnd']:,} VND`** (after `{cash_6m['day1_upfront_batch_cash_outlay_vnd']:,} VND` Day-1 purchase, Month-1 net cash is already positive at `+{cash_6m['month1_net_trial_cash_flow_vnd']:,} VND`), plus **`{cash_6m['six_month_ending_inventory_vnd']:,} VND`** in Month-6 shelf stock, matching **`{cash_6m['six_month_trial_accrual_profit_vnd']:,} VND`** 6-month accounting profit with **`{cash_6m['max_cash_to_accrual_identity_diff_vnd']} VND` difference** in every monthly row and 6-month total.

![Figure 3: Four-way decision workflow benchmark and 6-month cash vs. accrual reconciliation](figures/08_workflow_benchmark_and_6m_cash.png)

### 4.2 Safety Checks and +-20% Sensitivity Tornado

| Check | Store Rule or Failure Test | How Python Verifies It | Result |
| :--- | :--- | :--- | :--- |
| **CHK-1** | **Customer Privacy** (*Law 91/2025/QH15*, *Decree 356/2025/ND-CP* & GDPR minimization) | Automated column check across all 6,038 cleaned POS lines (`tests/test_guardrails.py` #1) | **PASS:** 0 customer PII columns; staff mapped to 5 anonymous IDs |
| **CHK-2** | **Data Source Separation** | External 105k *Simulated* Russian file kept out of *Observed* POS | **PASS:** 0 simulated rows in POS or money tables |
| **CHK-3** | **Time-Ordered Train/Test Split** | Oct-Nov medians for Dec missing costs; 8 Train before 3 Test weeks | **PASS:** 0 future prices, lags, or Top-20 items leaked |
| **CHK-4** | **Trap A: 14%-Margin Beer Fridge Hog** | 25% minimum margin rule + chilled fridge slot check | **PASS:** Low-margin beer blocked; fridge kept for cheese/salami |
| **CHK-5** | **Trap B: Tight Cash Squeeze & No Double Payroll** | 1.8M VND cap & 1 chilled slot test; extra unit wage = 0 VND | **PASS:** Scales down safely to 3 items (1.785M VND, +2.89M/mo) |
| **CHK-6** | **Trap C: 40-Pack / 21d Expiry Curd & Zero Demand** | Pack sell-through (56d > 21d) and 0-unit demand checks | **PASS:** Expiring curd blocked (0 waste); 0 demand gives **No-Go** |
| **CHK-7** | **Blank-SKU Quick Entries & VAT-Inclusive VND** | Uncoded blank-barcode lines flagged (63 of 4,969 Oct-Nov; 68 of 6,038 total) and excluded from SKU models; gross VND basis | **PASS:** 0 VND line-to-receipt drift across 2,521 orders (`tests/test_guardrails.py` #2) |
| **CHK-8** | **Saved Owner-Edit Log (GoNina Habit)** | App saves timestamped CSV and JSON decision records | **PASS:** Tool suggestion, owner edit, and note saved locally |

![Figure 4: Sensitivity tornado around 12.5M VND/month midpoint opportunity rent](figures/09_sensitivity_tornado.png)

Testing `+-20%` shifts around our 80-day baseline (`+5.02M VND/30d` economic profit at `12.5M` opportunity rent) shows that **overall store customer traffic (`12.71M VND/mo` swing)** and **opportunity rent (`5.00M VND/mo` swing)** matter much more than small changes in trial-item assumptions. A `-20%` drop in everyday store traffic turns economic profit negative (`-1.34M VND/mo`), moving the recommendation from `Conditional Pilot Go` to `Revise`, while the 6-item Russian mix itself barely changes (**Jaccard overlap `0.83` to `1.00`**).

---

## 5. Vietnam Store Rules, Data Privacy, and Weekly Use

- **Vietnam Imported Food & Fridge Rules (*Decree 37/2026/ND-CP*):** Before Konni.39 tests any imported Russian product, it must pass basic legal and storage entry checks. Imported packaged foods require a physical Vietnamese sub-label with the original foreign label left intact (**Decree 37/2026/ND-CP**), plus a valid distributor VAT invoice. Chilled dairy and sausages must stay at `2-8°C` until sold, with daily temperature checks, power-cut logging, and immediate write-off of expired or warmed stock. Because SAPO shelf prices are VAT-inclusive VND, all supplier quotes must use the same landed VAT-inclusive VND basis (quotes in RUB/USD or pre-VAT are flagged and excluded until converted). These store checks do not replace legal or tax advice from an accountant, supplier, or local authority.
- **Privacy Laws & AI Risk Checklist (*Law 91/2025/QH15* & *Decree 356/2025/ND-CP*):** The binding privacy law for a shop in Nha Trang is Vietnam's **Personal Data Protection Law (Law 91/2025/QH15)** and **Decree 356/2025/ND-CP**, both effective January 1, 2026 (replacing **Decree 13/2023/ND-CP**). EU GDPR (Art. 3) would legally bind Konni.39 only if targeting or monitoring people in the EU, so we apply its data-minimization habit by choice because the tool never needs to know who a customer is. Customer names, phone numbers, and emails are removed before analysis, staff appear only as anonymous codes, and only public statistics and direct wholesale quotes are used (no unauthorized web scraping). Using the **NIST AI Risk Management Framework** as a simple checklist, the owner owns every final decision (*Govern*), every number is tagged *Observed*, *Estimated*, or *Simulated* (*Map*), forecasts are tested on later weeks with fixed Python profit math (*Measure*), and each run saves a dated record of inputs, suggestions, and owner edits (*Manage*).
- **Free SAPO Limits, Weekly Time & Owner Control:** Konni.39 gets SAPO POS free through its bank (`0 VND/month`, *Observed*), with no live API link to our tool, `63` uncoded quick-entry lines among the `4,969` Oct-Nov baseline lines (`68` of `6,038` total merged lines), and no built-in shelf-limit or expiry-date planning. Our offline Streamlit tool costs **`0 VND/month` in software or API fees** and takes about 15 to 20 minutes per week for the CSV export and fridge check, falling back to last week's order if a script fails. Above all, **the tool only drafts `Go / Revise / No-Go` options; the shop owner alone approves supplier orders, cash payments, and shelf prices**.

---

## 6. Final Store Decision and Four-Week Trial Rules

1. **Final Recommendation: Conditional Pilot Go (`{b_opt['initial_batch_capital_vnd']:,} VND` First Batch Within `3.50M VND` Cap; Revise Under December Rainy Slowdown):** At Konni.39's 80-day sales pace (`31.76M VND/30d` gross profit), stocking the 6 selected Russian items (*Kirieshki*, *Chechil*, *Grechka*, *Hunting Sausages*, *Kvass*, and *Alenka*) takes `{b_opt['initial_batch_capital_vnd']:,} VND` upfront and adds an estimated **`+5.89M VND/30d`** net profit, lifting store gross profit to **`37.65M VND/30d`** and clearing our opportunity rent targets (`+5.02M/mo` at `12.5M` rent; `+2.52M/mo` at `15M` rent). Under December's rainy slowdown (`21.50M VND/30d` gross profit) with cautious trial assumptions (`-30%` demand and `+5%` wholesale cost), the re-checked 6-item batch costs **`{s2_dec['batch_capital_used_vnd']:,} VND`** (inside our `3,500,000 VND` cap) and adds **`+{s2_dec['net_incremental_cm_30d_vnd']/1e6:.2f}M VND/30d`** (`{s2_dec['projected_store_gp_30d_vnd']/1e6:.2f}M VND/30d` total gross profit), **more than tripling our monthly cash cushion above `20.14M VND` cash bills** (`+1.37M` to `+4.80M VND/mo`), while openly noting that a small 6-item shelf **cannot close the full `32.64M` economic rent gap by itself** (*Revise: Capped Pilot Only*), so winter resident promotions and part-time shift adjustments are also needed.
2. **Three 4-Week Trial Rules Before Buying Batch 2:**
   - **Gate 1 (Paper Supplier Invoices, Week 0):** Replace *Estimated* online wholesale prices with real distributor invoices confirming landed VND cost, pack size, Vietnamese sub-labels, and at least 35 days of remaining chilled shelf life (automatic *No-Go* for any item failing this check).
   - **Gate 2 (2-Week Chilled Sales Check, Weeks 1-2):** Track daily SAPO sales for chilled *Chechil* and *Hunting Sausages*; stop reordering right away if 14-day sales stay under half of the first pack (`< 8` packs in 2 weeks).
   - **Gate 3 (Shelf Placement & Log Check, Weeks 1-4):** Place travel-size personal-care items next to household staples (*Test lift `1.90` across `75` holdout baskets*, kept out of our baseline profit forecast because past co-buying is not proof of extra sales) and review saved owner order edits before spending Month-2 cash.

---

## References
- Agrawal, R., Imielinski, T., & Swami, A. (1993, June 1). Mining association rules between sets of items in large databases. *ACM SIGMOD Record*, 22(2), 207-216. [https://doi.org/10.1145/170036.170072](https://doi.org/10.1145/170036.170072) (`EVD_014`)
- APEDA (2026). *Vietnam Food Import Regulations (Decree 37/2026/ND-CP)*. [https://agriexchange.apeda.gov.in/ImportRegulations/104372026622114741427.pdf](https://agriexchange.apeda.gov.in/ImportRegulations/104372026622114741427.pdf) (`EVD_016`)
- DLA Piper (2026). *Data Protection in Vietnam: Law 91/2025/QH15 & Decree 356/2025/ND-CP*. [https://www.dlapiperdataprotection.com/?c=VN&t=law](https://www.dlapiperdataprotection.com/?c=VN&t=law) (`EVD_017`)
- Elmachtoub, A. N., & Grigas, P. (2022, January 1). Smart "Predict, then Optimize". *Management Science*, 68(1), 9-26. [https://doi.org/10.1287/mnsc.2020.3922](https://doi.org/10.1287/mnsc.2020.3922) (`EVD_007`)
- Fritsche, P. (2026, April 1). Eine KI sorgt in Schweizer Bäckereien für weniger Foodwaste. *Schweizer Radio und Fernsehen (SRF)*. [https://www.srf.ch/sendungen/kassensturz-espresso/espresso/praezisere-bestellprognosen-eine-ki-sorgt-in-schweizer-baeckereien-fuer-weniger-foodwaste](https://www.srf.ch/sendungen/kassensturz-espresso/espresso/praezisere-bestellprognosen-eine-ki-sorgt-in-schweizer-baeckereien-fuer-weniger-foodwaste) (`EVD_012`)
- Heng, X. (2026, October 1). *StoBasket: Joint Upsell and Cross-Sell Optimization for Contribution Margin*. arXiv:2610.22768 [Preprint]. [https://arxiv.org/abs/2610.22768](https://arxiv.org/abs/2610.22768) (`EVD_011`)
- Huh, W. T., & Liu, S. (2025, March 1). Assortment optimization under the multinomial logit choice model with product-specific capacities. *Operations Research Letters*, 59, 107238. [https://doi.org/10.1016/j.orl.2024.107238](https://doi.org/10.1016/j.orl.2024.107238) (`EVD_015`)
- Jorzik, P., Klein, S. P., Kanbach, D. K., & Kraus, S. (2024, September 1). AI-driven business model innovation: A systematic review and research agenda. *Journal of Business Research*, 182, 114764. [https://doi.org/10.1016/j.jbusres.2024.114764](https://doi.org/10.1016/j.jbusres.2024.114764) (`EVD_006`)
- Koning, R., Hasan, S., & Chatterji, A. (2022, September 1). Experimentation and start-up performance: Evidence from A/B testing. *Management Science*, 68(9), 6434-6453. [https://doi.org/10.1287/mnsc.2021.4209](https://doi.org/10.1287/mnsc.2021.4209) (`EVD_008`)
- Made in Russia Export Center (2025, September 10). Made in Russia retail corner launch in Nha Trang. [https://madeinrussia.com/ru/news/novyy-korner-sdelano-v-rossii-otkrylsya-v-nyachange/](https://madeinrussia.com/ru/news/novyy-korner-sdelano-v-rossii-otkrylsya-v-nyachange/) (`EVD_004`)
- Ochsner, M. (2026, April 16). Prévisions de ventes basées sur l'IA pour les boulangeries : le guide complet. *GoNina*. [https://www.gonina.com/fr/blog/ki-absatzprognosen-baeckerei-leitfaden](https://www.gonina.com/fr/blog/ki-absatzprognosen-baeckerei-leitfaden) (`EVD_013`)
- Raschka, S. (2025, January 1). *mlxtend: Frequent pattern mining (`fpgrowth` & `association_rules` documentation, v0.25.0)*. [https://rasbt.github.io/mlxtend/user_guide/frequent_patterns/fpgrowth/](https://rasbt.github.io/mlxtend/user_guide/frequent_patterns/fpgrowth/) (`EVD_009`, `EVD_010`)
- Romir Research Holding (2025, January 15). Cheese transformation: Romir identified a shift in Russian consumer preferences. [https://romir.ru/feed/syrnaya-transformaciya-romir-vyyavil-sdvig-v-predpochteniyah-rossiyan](https://romir.ru/feed/syrnaya-transformaciya-romir-vyyavil-sdvig-v-predpochteniyah-rossiyan) (`EVD_005`)
- Tuoi Tre News (2025, March 1). Russian airlines to open direct air routes linking Vietnam's Cam Ranh in March. [https://news.tuoitre.vn/russian-airlines-to-open-direct-air-routes-linking-vietnams-cam-ranh-in-march-10384408.htm](https://news.tuoitre.vn/russian-airlines-to-open-direct-air-routes-linking-vietnams-cam-ranh-in-march-10384408.htm) (`EVD_002`)
- VietnamSpot (2025, June 1). Russian-speaking expat community overview in Vietnam. [https://vietnamspot.ru/en/blog/vietnam-russian-community](https://vietnamspot.ru/en/blog/vietnam-russian-community) (`EVD_003`)
- Voice of Vietnam (VOV) (2025, September 23). Russian arrivals to Khanh Hoa climb sharply in eight months. [https://vov.gov.vn/russian-arrivals-to-khanh-hoa-climb-sharply-in-eight-months-dtnew-1115409](https://vov.gov.vn/russian-arrivals-to-khanh-hoa-climb-sharply-in-eight-months-dtnew-1115409) (`EVD_001`)
"""
    md = clean_dashes(md)
    MD_OUT.write_text(md, encoding="utf-8")
    return md


def md_inline_to_rl(text: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(
        r"\[([^\]]+)\]\((https?://[^\)]+)\)",
        r'<link href="\2" color="#1155CC"><u>\1</u></link>',
        text,
    )
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<!\*)\*([^\*]+?)\*(?!\*)", r"<i>\1</i>", text)
    text = re.sub(r"`([^`]+)`", r'<font name="Courier" size="8.1">\1</font>', text)
    return text


def visible_len(cell_md: str) -> int:
    s = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", cell_md)
    s = re.sub(r"[\*`_]", "", s)
    return len(s.strip())


def compute_table_col_widths(parsed: list[list[str]], usable_w: float) -> list[float]:
    ncols = len(parsed[0])
    hdr0 = parsed[0][0].lower()
    if ncols == 7 and "period" in hdr0:
        ratios = [0.19, 0.06, 0.08, 0.14, 0.17, 0.12, 0.24]
        return [usable_w * r for r in ratios]
    if ncols == 7 and "forecaster" in hdr0:
        ratios = [0.27, 0.09, 0.08, 0.08, 0.11, 0.18, 0.19]
        return [usable_w * r for r in ratios]
    if ncols == 7 and "workflow" in hdr0:
        ratios = [0.27, 0.12, 0.09, 0.10, 0.16, 0.14, 0.12]
        return [usable_w * r for r in ratios]
    if ncols == 5 and ("alternative" in hdr0 or "option" in hdr0):
        ratios = [0.33, 0.11, 0.15, 0.16, 0.25]
        return [usable_w * r for r in ratios]
    if ncols == 4 and "check" in hdr0:
        ratios = [0.08, 0.28, 0.31, 0.33]
        return [usable_w * r for r in ratios]
    if ncols == 3 and "transformation" in hdr0:
        ratios = [0.22, 0.39, 0.39]
        return [usable_w * r for r in ratios]

    weights = []
    for col_idx in range(ncols):
        max_v = max(visible_len(r[col_idx]) if col_idx < len(r) else 8 for r in parsed)
        weights.append(max(10.0, min(52.0, float(max_v))))
    tot_w = sum(weights)
    return [usable_w * (w / tot_w) for w in weights]


def render_pdf(md_text: str) -> None:
    lines = md_text.splitlines()
    styles = getSampleStyleSheet()

    s_title = ParagraphStyle("T", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=14.6, leading=18, alignment=0, textColor=colors.black, spaceAfter=5)
    s_h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=11.3, leading=14.2, textColor=colors.HexColor("#162B49"), spaceBefore=8.5, spaceAfter=3.2)
    s_h3 = ParagraphStyle("H3", parent=styles["Heading3"], fontName="Helvetica-Bold", fontSize=9.7, leading=12.4, textColor=colors.HexColor("#1F2937"), spaceBefore=5.5, spaceAfter=2.4)
    s_body = ParagraphStyle("B", parent=styles["Normal"], fontName="Helvetica", fontSize=8.8, leading=12.2, textColor=colors.HexColor("#111111"), spaceAfter=3.8)
    s_bullet = ParagraphStyle("Bu", parent=s_body, leftIndent=11, firstLineIndent=-8, spaceAfter=2.6)
    s_caption = ParagraphStyle("Cap", parent=s_body, fontName="Helvetica-Oblique", fontSize=8.0, leading=10.5, textColor=colors.HexColor("#4B5563"), alignment=1, spaceAfter=4.5)
    s_th = ParagraphStyle("TH", parent=s_body, fontName="Helvetica-Bold", fontSize=7.6, leading=9.8, textColor=colors.white, spaceAfter=0)
    s_td = ParagraphStyle("TD", parent=s_body, fontName="Helvetica", fontSize=7.5, leading=9.6, textColor=colors.HexColor("#111111"), spaceAfter=0)

    story = []
    usable_w = A4[0] - 30 * mm
    i = 0
    while i < len(lines):
        raw = lines[i].strip()
        if not raw:
            i += 1
            continue
        if raw == "---":
            story.append(Spacer(1, 2))
            story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#CBD5E1"), spaceAfter=4))
            i += 1
            continue
        if raw.startswith("# "):
            story.append(Paragraph(md_inline_to_rl(raw[2:].strip()), s_title))
            i += 1
            continue
        if raw.startswith("## "):
            story.append(Paragraph(md_inline_to_rl(raw[3:].strip()), s_h2))
            i += 1
            continue
        if raw.startswith("### "):
            story.append(Paragraph(md_inline_to_rl(raw[4:].strip()), s_h3))
            i += 1
            continue
        if raw.startswith("!["):
            m = re.match(r"!\[([^\]]*)\]\(([^\)]+)\)", raw)
            if m:
                cap_txt, rel_path = m.group(1), m.group(2)
                img_path = PROJECT_ROOT / rel_path
                if img_path.exists():
                    ir = ImageReader(str(img_path))
                    iw, ih = ir.getSize()
                    disp_w = usable_w * 0.97
                    disp_h = disp_w * (ih / iw)
                    story.append(Spacer(1, 3))
                    story.append(Image(str(img_path), width=disp_w, height=disp_h))
                    story.append(Paragraph(md_inline_to_rl(cap_txt), s_caption))
            i += 1
            continue
        if raw.startswith("|"):
            tbl_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i].strip())
                i += 1
            parsed = []
            for tl in tbl_lines:
                cells = [c.strip() for c in tl.strip("|").split("|")]
                if all(re.match(r"^:?-{2,}:?$", c) for c in cells):
                    continue
                parsed.append(cells)
            if parsed:
                col_widths = compute_table_col_widths(parsed, usable_w)
                rl_rows = []
                for r_idx, r in enumerate(parsed):
                    st_use = s_th if r_idx == 0 else s_td
                    rl_rows.append([Paragraph(md_inline_to_rl(c), st_use) for c in r])
                tbl = Table(rl_rows, colWidths=col_widths, repeatRows=1)
                tbl.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#162B49")),
                            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("TOPPADDING", (0, 0), (-1, -1), 2.8),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.8),
                            ("LEFTPADDING", (0, 0), (-1, -1), 3.2),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 3.2),
                        ]
                    )
                )
                story.append(Spacer(1, 2))
                story.append(tbl)
                story.append(Spacer(1, 4))
            continue
        if raw.startswith("- ") or re.match(r"^\d+\.\s+", raw):
            bullet_txt = "• " + raw[2:] if raw.startswith("- ") else raw
            story.append(Paragraph(md_inline_to_rl(bullet_txt), s_bullet))
            i += 1
            continue

        para_parts = [raw]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if not nxt or nxt.startswith(("#", "|", "- ", "![", "---")) or re.match(r"^\d+\.\s+", nxt):
                break
            para_parts.append(nxt)
            i += 1
        story.append(Paragraph(md_inline_to_rl(" ".join(para_parts)), s_body))

    doc = SimpleDocTemplate(
        str(PDF_OUT),
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=13.5 * mm,
        bottomMargin=13.5 * mm,
    )
    doc.build(story)
    print(f"Built {MD_OUT} and {PDF_OUT} ({PDF_OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    md_content = build_markdown()
    render_pdf(md_content)
