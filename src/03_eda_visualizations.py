"""Generate 4 Course-2-compliant EDA charts for the Nov 24 presentation.

Charts follow Prof. Osmani's checklist (cours2.pdf p. 71-79, 103):
- Message-driven titles + clear subtitle/units/period/source footer
- Bars start at zero, sorted descending, no 3D, no pie charts
- Displays Revenue, Gross Profit, Gross Margin %, and sample counts (n)
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd

LINE_PATH = Path("data/clean/sapo_clean.csv")
ORDER_PATH = Path("data/clean/sapo_orders_summary.csv")
FIG_DIR = Path("figures")

def build_source_footer(df: pd.DataFrame, orders: pd.DataFrame) -> str:
    d_min = str(orders["order_datetime"].min())[:10]
    d_max = str(orders["order_datetime"].max())[:16]
    obs_pct = (df["cost_status"] != "Estimated_Category_Median").mean() * 100
    return f"Source: Konni39 Nha Trang SAPO POS (Observed, {d_min} to {d_max}; {len(orders):,} paid orders, {len(df):,} line items; {obs_pct:.1f}% observed cost)"


def setup_style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": "#CCCCCC",
            "axes.linewidth": 1.0,
            "font.family": "DejaVu Sans",
            "axes.titlesize": 16,
            "axes.labelsize": 13,
            "xtick.labelsize": 12,
            "ytick.labelsize": 12.5,
        }
    )


def chart_1_category_revenue_margin(df: pd.DataFrame, footer: str) -> Path:
    cat = (
        df.groupby("category_en", as_index=False)
        .agg(
            revenue_vnd=("line_net_vnd", "sum"),
            gross_profit_vnd=("line_gross_profit_vnd", "sum"),
            units=("quantity", "sum"),
        )
        .sort_values("revenue_vnd", ascending=True)
    )
    cat["rev_m"] = cat["revenue_vnd"] / 1e6
    cat["gp_m"] = cat["gross_profit_vnd"] / 1e6
    cat["margin_pct"] = (cat["gross_profit_vnd"] / cat["revenue_vnd"]) * 100

    fig, ax = plt.subplots(figsize=(11.5, 6.2), dpi=200)
    y = np.arange(len(cat))
    h = 0.38

    bars_rev = ax.barh(y + h / 2, cat["rev_m"], height=h, color="#13294B", label="Net Revenue (Million VND)")
    gp_colors = ["#C81E2B" if m < 15 else "#1F6E5C" for m in cat["margin_pct"]]
    bars_gp = ax.barh(y - h / 2, cat["gp_m"], height=h, color=gp_colors, label="Gross Profit (Teal; Crimson = <15% Margin)")

    for i, row in enumerate(cat.itertuples()):
        ax.text(row.rev_m + 1.0, i + h / 2, f"{row.rev_m:.1f}M", va="center", fontsize=11.5, color="#13294B", fontweight="bold")
        gp_col = "#C81E2B" if row.margin_pct < 15 else "#1F6E5C"
        ax.text(row.gp_m + 1.0, i - h / 2, f"+{row.gp_m:.1f}M ({row.margin_pct:.1f}%)", va="center", fontsize=11, color=gp_col, fontweight="bold")

    ax.set_yticks(y)
    ax.set_yticklabels(cat["category_en"], fontsize=12.5, fontweight="bold")
    ax.set_xlim(0, cat["rev_m"].max() * 1.30)
    ax.set_xlabel("Amount (Million VND)", fontsize=12.5, fontweight="bold")
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#DDDDDD", fontsize=11.5)

    tot_rev_m = cat["rev_m"].sum()
    tot_gp_m = cat["gp_m"].sum()
    blended_m = (tot_gp_m / tot_rev_m) * 100
    beer_m = cat.loc[cat["category_en"] == "Beer & Alcohol", "margin_pct"].iloc[0]
    drinks_m = cat.loc[cat["category_en"] == "Soft Drinks & Energy", "margin_pct"].iloc[0]
    snacks_m = cat.loc[cat["category_en"] == "Snacks & Confectionery", "margin_pct"].iloc[0]

    fig.suptitle(
        f"Beer Has the Lowest Margin ({beer_m:.1f}%); Drinks & Snacks Yield {min(drinks_m, snacks_m):.0f}–{max(drinks_m, snacks_m):.0f}%",
        x=0.02,
        y=0.97,
        ha="left",
        fontsize=15.5,
        fontweight="bold",
    )
    fig.text(
        0.02,
        0.915,
        f"Net Revenue vs. Gross Profit & Margin (%) by Category — Blended Store Margin: {blended_m:.1f}% ({tot_gp_m:.1f}M / {tot_rev_m:.1f}M VND)",
        fontsize=11.5,
        color="#444444",
    )
    fig.text(0.01, 0.01, footer, fontsize=9.5, color="#555555")
    plt.tight_layout(rect=[0, 0.035, 1, 0.90])

    out = FIG_DIR / "01_category_revenue_and_margin.png"
    fig.savefig(out, dpi=200)
    plt.close(fig)
    return out


def chart_2_hourly_weekday_heatmap(orders: pd.DataFrame, footer: str) -> Path:
    day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    pivot = (
        orders.pivot_table(
            index="day_of_week",
            columns="order_hour",
            values="order_total_vnd",
            aggfunc="sum",
            fill_value=0,
        )
        .reindex(day_order)
    )
    all_hours = list(range(8, 22))
    pivot = pivot.reindex(columns=all_hours, fill_value=0) / 1e6

    fig, ax = plt.subplots(figsize=(12.0, 5.6), dpi=200)
    im = ax.imshow(pivot.values, aspect="auto", cmap="Blues", vmin=0, vmax=8.5)

    ax.set_xticks(np.arange(len(all_hours)))
    ax.set_xticklabels([f"{h:02d}h" for h in all_hours], fontsize=11.5, fontweight="bold")
    ax.set_yticks(np.arange(len(day_order)))
    ax.set_yticklabels(day_order, fontsize=12, fontweight="bold")
    ax.set_xlabel("Hour of Day (Store Open Hours)", fontsize=12, fontweight="bold")

    for r in range(pivot.shape[0]):
        for c in range(pivot.shape[1]):
            val = pivot.values[r, c]
            is_launch = (r == 4 and c in (1, 2))  # Fri 09h-10h
            if is_launch:
                ax.add_patch(plt.Rectangle((c - 0.5, r - 0.5), 1, 1, facecolor="#C81E2B", edgecolor="white", linewidth=1.2))
                ax.text(c, r, f"{val:.1f}", ha="center", va="center", fontsize=10, fontweight="bold", color="white")
            elif val >= 0.5:
                txt_color = "white" if val >= 4.5 else "#13294B"
                ax.text(c, r, f"{val:.1f}", ha="center", va="center", fontsize=10, fontweight="bold", color=txt_color)

    cbar = fig.colorbar(im, ax=ax, pad=0.02)
    cbar.set_label("Net Revenue (Million VND) | Red = Oct 9 Launch Outlier", fontsize=10.5, fontweight="bold")

    full_days = orders[~orders["is_partial_day"]]
    evening_share = full_days.loc[full_days["order_hour"].between(17, 21), "order_total_vnd"].sum() / full_days["order_total_vnd"].sum() * 100

    fig.suptitle(
        f"Store Launch Outlier (Fri 09–10h) vs. Recurring Evening Peak ({evening_share:.0f}% Rev in 17–21h)",
        x=0.02,
        y=0.97,
        ha="left",
        fontsize=14.5,
        fontweight="bold",
    )
    fig.text(
        0.02,
        0.915,
        "Net Revenue (Million VND) by Day of Week & Hour — Final day 2026-11-21 ends at 16:44 (partial day)",
        fontsize=11,
        color="#444444",
    )
    fig.text(0.01, 0.01, footer, fontsize=9.5, color="#555555")
    plt.tight_layout(rect=[0, 0.035, 1, 0.90])

    out = FIG_DIR / "02_hourly_weekday_heatmap.png"
    fig.savefig(out, dpi=200)
    plt.close(fig)
    return out


def chart_3_customer_segments(orders: pd.DataFrame, footer: str) -> Path:
    seg = (
        orders.groupby("customer_segment", as_index=False)
        .agg(
            orders=("order_id", "count"),
            revenue_vnd=("order_total_vnd", "sum"),
            gross_profit_vnd=("order_gross_profit_vnd", "sum"),
            aov_vnd=("order_total_vnd", "mean"),
        )
        .sort_values("revenue_vnd", ascending=True)
    )
    total_orders = seg["orders"].sum()
    seg["rev_m"] = seg["revenue_vnd"] / 1e6
    seg["gp_m"] = seg["gross_profit_vnd"] / 1e6
    seg["order_share_pct"] = seg["orders"] / total_orders * 100
    seg["aov_k"] = seg["aov_vnd"] / 1e3

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.4), dpi=200, gridspec_kw={"width_ratios": [1.35, 1]})
    y = np.arange(len(seg))
    h = 0.36

    ax1.barh(y, seg["rev_m"], height=0.55, color="#13294B", label="Net Revenue (Million VND)")
    for i, row in enumerate(seg.itertuples()):
        ax1.text(row.rev_m + 3, i, f"{row.rev_m:.1f}M (n={row.orders:,}, {row.order_share_pct:.1f}%)", va="center", fontsize=10.8, fontweight="bold", color="#13294B")

    ax1.set_yticks(y)
    ax1.set_yticklabels([s.replace("_", " ") for s in seg["customer_segment"]], fontsize=11.8, fontweight="bold")
    ax1.set_xlim(0, seg["rev_m"].max() * 1.66)
    ax1.set_xlabel("Net Revenue (Million VND)", fontsize=11.5, fontweight="bold")
    ax1.set_title(f"Total Net Revenue & Order Share (n = {total_orders:,})", fontsize=12, fontweight="bold", loc="left")
    ax1.grid(axis="x", linestyle="--", alpha=0.35)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    overall_mean_k = orders["order_total_vnd"].mean() / 1e3
    overall_med_k = orders["order_total_vnd"].median() / 1e3
    colors = ["#94A3B8" if s != "Russian" else "#C81E2B" for s in seg["customer_segment"]]
    ax2.barh(y, seg["aov_k"], height=0.55, color=colors)
    ax2.axvline(overall_med_k, color="#13294B", linestyle="--", linewidth=1.6)
    ax2.text(overall_med_k + 3, 4.42, f"Median {overall_med_k:.0f}k", fontsize=9.8, fontweight="bold", color="#13294B", va="center")
    for i, row in enumerate(seg.itertuples()):
        note = f" (n={row.orders}, small)" if row.orders < 30 else ""
        col = "#C81E2B" if row.customer_segment == "Russian" else "#334155"
        ax2.text(
            row.aov_k + 4,
            i,
            f"{row.aov_k:,.0f}k{note}",
            va="center",
            fontsize=10.8,
            fontweight="bold",
            color=col,
        )
    ax2.set_yticks(y)
    ax2.set_yticklabels([""] * len(seg))
    ax2.set_xlim(0, seg["aov_k"].max() * 1.56)
    ax2.set_ylim(-0.6, 4.75)
    ax1.set_ylim(-0.6, 4.75)
    ax2.set_xlabel("Mean Order Value (Thousand VND)", fontsize=11.5, fontweight="bold")
    ax2.set_title(f"AOV (Mean {overall_mean_k:.0f}k vs. Median {overall_med_k:.0f}k)", fontsize=12, fontweight="bold", loc="left")
    ax2.grid(axis="x", linestyle="--", alpha=0.35)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    rus_ord_share = seg.loc[seg["customer_segment"] == "Russian", "order_share_pct"].iloc[0]
    rus_rev_share = seg.loc[seg["customer_segment"] == "Russian", "revenue_vnd"].iloc[0] / seg["revenue_vnd"].sum() * 100
    fig.suptitle(
        f"Russian Customers Represent {rus_ord_share:.1f}% of All Orders and {rus_rev_share:.1f}% of Revenue (Observed POS Tags)",
        x=0.02,
        ha="left",
        fontsize=15,
        fontweight="bold",
        y=0.97,
    )
    fig.text(0.01, 0.01, footer, fontsize=9.5, color="#555555")
    plt.tight_layout(rect=[0, 0.04, 1, 0.91])

    out = FIG_DIR / "03_customer_segment_comparison.png"
    fig.savefig(out, dpi=200)
    plt.close(fig)
    return out


def chart_4_top10_products(df: pd.DataFrame, footer: str) -> Path:
    prod = (
        df.groupby("product_name_en", as_index=False)
        .agg(
            revenue_vnd=("line_net_vnd", "sum"),
            gross_profit_vnd=("line_gross_profit_vnd", "sum"),
            units=("quantity", "sum"),
            category=("category_en", "first"),
        )
        .sort_values("revenue_vnd", ascending=False)
        .head(10)
        .sort_values("revenue_vnd", ascending=True)
    )
    prod["rev_m"] = prod["revenue_vnd"] / 1e6
    prod["gp_m"] = prod["gross_profit_vnd"] / 1e6
    prod["margin_pct"] = (prod["gross_profit_vnd"] / prod["revenue_vnd"]) * 100
    def clean_label(name: str) -> str:
        repl = {
            "Seasoning Powder Youki Extract Chicken & Vegetables 520g": "Youki Chicken & Veg Seasoning 520g",
            "Bone Broth Weiba concentrated Special Box 1 kg": "Weiba Bone Broth Box 1kg",
            "Drink The Collagen Shiseido Beauty Wellness 50ml": "Shiseido The Collagen Drink 50ml",
            "Rice Bran Oil Ajinomoto Rice Germ Extract 1L": "Ajinomoto Rice Bran Oil 1L",
            "Sunscreen Milk Anessa SPF50+ PA++++ 60ml - Nourishing Skin": "Anessa Sunscreen Milk 60ml",
            "Toilet Paper Nepia Cherry Blossom Scent 12 Roll (New)": "Nepia Toilet Paper 12 Rolls",
            "Body Wash Kumano Hatomugi Brightening Moisturizer 800ml": "Kumano Hatomugi Body Wash 800ml",
            "Fabric Softener Fragancia 1500ml - Fresh Scent": "Fragancia Fabric Softener 1500ml",
        }
        s = repl.get(name, name)
        return s[:46] + "…" if len(s) > 48 else s

    prod["short_name"] = prod["product_name_en"].apply(clean_label)

    fig, ax = plt.subplots(figsize=(12.2, 5.8), dpi=200)
    y = np.arange(len(prod))

    ax.barh(y, prod["rev_m"], height=0.62, color="#B8C9E0", label="Net Revenue (Million VND)")
    gp_colors = ["#C81E2B" if m <= 12 else "#1F6E5C" for m in prod["margin_pct"]]
    ax.barh(y, prod["gp_m"], height=0.62, color=gp_colors, label="Gross Profit Portion (Crimson = ≤12% Margin)")

    for i, row in enumerate(prod.itertuples()):
        ax.text(
            row.rev_m + 0.08,
            i,
            f"{row.rev_m:.2f}M  |  +{row.gp_m:.2f}M ({row.margin_pct:.0f}%)",
            va="center",
            fontsize=10.5,
            fontweight="bold",
            color="#13294B",
        )

    ax.set_yticks(y)
    ax.set_yticklabels(prod["short_name"], fontsize=11, fontweight="bold")
    ax.set_xlim(0, prod["rev_m"].max() * 1.44)
    ax.set_xlabel("Amount (Million VND)", fontsize=12, fontweight="bold")
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#DDDDDD", fontsize=11)

    top1 = prod.iloc[-1]
    best_gp = prod.loc[prod["gp_m"].idxmax()]
    fig.suptitle(
        f"Top Sales: {top1['short_name'][:24]} ({top1['rev_m']:.2f}M, {top1['margin_pct']:.0f}%); Top Gross Profit: {best_gp['short_name'][:22]} (+{best_gp['gp_m']:.2f}M, {best_gp['margin_pct']:.0f}%)",
        x=0.02,
        y=0.97,
        ha="left",
        fontsize=14,
        fontweight="bold",
    )
    fig.text(
        0.02,
        0.915,
        "Top 10 unique SKUs after merging split SAPO variant names — Net Revenue vs. Gross Profit & Margin %",
        fontsize=11,
        color="#444444",
    )
    fig.text(0.01, 0.01, footer, fontsize=9.5, color="#555555")
    plt.tight_layout(rect=[0, 0.035, 1, 0.90])

    out = FIG_DIR / "04_top10_products_profit_vs_margin.png"
    fig.savefig(out, dpi=200)
    plt.close(fig)
    return out


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    setup_style()
    df = pd.read_csv(LINE_PATH)
    orders = pd.read_csv(ORDER_PATH)
    footer = build_source_footer(df, orders)

    outputs = [
        chart_1_category_revenue_margin(df, footer),
        chart_2_hourly_weekday_heatmap(orders, footer),
        chart_3_customer_segments(orders, footer),
        chart_4_top10_products(df, footer),
    ]
    for p in outputs:
        print("Generated:", p)


if __name__ == "__main__":
    main()
