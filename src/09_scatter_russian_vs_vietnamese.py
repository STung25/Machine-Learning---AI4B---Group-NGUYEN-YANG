"""Generate side-by-side scatter plots comparing Russian vs. Local Vietnamese orders."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd

ORDER_PATH = Path("data/clean/sapo_orders_summary.csv")
OUT_PATH = Path("figures/05_scatter_russian_vs_vietnamese.png")

RUS_COLOR = "#C81E2B"   # Konni Crimson
VN_COLOR = "#13294B"    # Deep Navy


def main() -> None:
    orders = pd.read_csv(ORDER_PATH)
    sub = orders[orders["customer_segment"].isin(["Russian", "Local_Vietnamese"])].copy()
    sub["aov_k"] = sub["order_total_vnd"] / 1e3
    sub["margin_pct"] = (sub["order_gross_profit_vnd"] / sub["order_total_vnd"]) * 100

    rus = sub[sub["customer_segment"] == "Russian"].copy()
    vn = sub[sub["customer_segment"] == "Local_Vietnamese"].copy()

    rng = np.random.default_rng(42)
    # Slight multiplicative jitter on discrete unit counts for log-axis readability
    rus_units_j = rus["total_units"] * rng.uniform(0.92, 1.08, size=len(rus))
    vn_units_j = vn["total_units"] * rng.uniform(0.92, 1.08, size=len(vn))

    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": "#CBD5E1",
            "font.family": "DejaVu Sans",
        }
    )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 5.9), dpi=220)

    # --- PANEL 1: Order Value (log) vs. Gross Margin (%) ---
    ax1.axhline(0, color="#94A3B8", linestyle=":", linewidth=1.1, zorder=1)
    ax1.scatter(
        rus["aov_k"],
        rus["margin_pct"],
        s=24,
        alpha=0.22,
        color=RUS_COLOR,
        edgecolors="none",
        label=f"Russian (n={len(rus):,})",
        zorder=2,
    )
    ax1.scatter(
        vn["aov_k"],
        vn["margin_pct"],
        s=34,
        alpha=0.82,
        color=VN_COLOR,
        edgecolors="white",
        linewidth=0.5,
        label=f"Local Vietnamese (n={len(vn)})",
        zorder=3,
    )

    # Median crosshairs
    rus_med_x, rus_med_y = rus["aov_k"].median(), rus["margin_pct"].median()
    vn_med_x, vn_med_y = vn["aov_k"].median(), vn["margin_pct"].median()
    ax1.scatter([rus_med_x], [rus_med_y], marker="D", s=110, color=RUS_COLOR, edgecolors="white", linewidth=1.4, zorder=5, label=f"Russian Median ({rus_med_x:.0f}k, {rus_med_y:.1f}%)")
    ax1.scatter([vn_med_x], [vn_med_y], marker="D", s=110, color=VN_COLOR, edgecolors="white", linewidth=1.4, zorder=5, label=f"Vietnamese Median ({vn_med_x:.0f}k, {vn_med_y:.1f}%)")

    ax1.set_xscale("log")
    ticks_k = [5, 10, 25, 50, 100, 250, 500, 1000, 2500]
    ax1.set_xticks(ticks_k)
    ax1.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{int(x)}k" if x < 1000 else f"{x/1000:g}M"))
    ax1.xaxis.set_minor_formatter(mticker.NullFormatter())
    ax1.set_ylim(-60, 105)
    ax1.set_xlabel("Order Total (Log Scale, VND)", fontsize=11, fontweight="bold")
    ax1.set_ylabel("Order Gross Margin (%)", fontsize=11, fontweight="bold")
    ax1.set_title("1. Basket Size vs. Order Gross Margin (%)", fontsize=12.5, fontweight="bold", loc="left", color="#13294B")
    ax1.grid(True, linestyle="--", alpha=0.3)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.8)

    # --- PANEL 2: Total Units (log + jitter) vs. Order Value (log) ---
    ax2.scatter(
        rus_units_j,
        rus["aov_k"],
        s=24,
        alpha=0.22,
        color=RUS_COLOR,
        edgecolors="none",
        label=f"Russian (Mean {rus['total_units'].mean():.1f} units)",
        zorder=2,
    )
    ax2.scatter(
        vn_units_j,
        vn["aov_k"],
        s=34,
        alpha=0.82,
        color=VN_COLOR,
        edgecolors="white",
        linewidth=0.5,
        label=f"Local Vietnamese (Mean {vn['total_units'].mean():.1f} units)",
        zorder=3,
    )

    ax2.scatter([rus["total_units"].median()], [rus_med_x], marker="D", s=110, color=RUS_COLOR, edgecolors="white", linewidth=1.4, zorder=5, label=f"Russian Median ({rus['total_units'].median():.0f} units, {rus_med_x:.0f}k)")
    ax2.scatter([vn["total_units"].median()], [vn_med_x], marker="D", s=110, color=VN_COLOR, edgecolors="white", linewidth=1.4, zorder=5, label=f"Vietnamese Median ({vn['total_units'].median():.0f} units, {vn_med_x:.0f}k)")

    ax2.set_xscale("log")
    ax2.set_yscale("log")
    unit_ticks = [1, 2, 3, 5, 10, 20, 50, 120]
    ax2.set_xticks(unit_ticks)
    ax2.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{int(x)}"))
    ax2.xaxis.set_minor_formatter(mticker.NullFormatter())
    ax2.set_yticks(ticks_k)
    ax2.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{int(x)}k" if x < 1000 else f"{x/1000:g}M"))
    ax2.yaxis.set_minor_formatter(mticker.NullFormatter())
    ax2.set_xlabel("Total Units in Order (Log Scale, Jittered)", fontsize=11, fontweight="bold")
    ax2.set_ylabel("Order Total (Log Scale, VND)", fontsize=11, fontweight="bold")
    ax2.set_title("2. Units per Order vs. Basket Size", fontsize=12.5, fontweight="bold", loc="left", color="#13294B")
    ax2.grid(True, linestyle="--", alpha=0.3)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.8)

    fig.suptitle(
        f"Russian Shoppers Buy Larger Baskets (Med {rus_med_x:.0f}k vs. {vn_med_x:.0f}k), While Vietnamese Orders Yield Higher Median Margin ({vn_med_y:.1f}% vs. {rus_med_y:.1f}%)",
        x=0.02,
        y=0.97,
        ha="left",
        fontsize=12.3,
        fontweight="bold",
        color="#13294B",
    )
    fig.text(
        0.02,
        0.915,
        "Each dot = 1 paid order (Russian n = 1,248; Local Vietnamese n = 110) — Log scales prevent large bulk orders from hiding everyday baskets",
        fontsize=10.2,
        color="#475569",
    )
    fig.text(
        0.02,
        0.012,
        "Source: Konni.39 Nha Trang SAPO POS (Observed POS customer tags, Oct 9 – Nov 21, 2026; diamonds mark group medians)",
        fontsize=9,
        color="#64748B",
    )
    plt.tight_layout(rect=[0, 0.035, 1, 0.89])

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PATH, dpi=220)
    plt.close(fig)
    print("Generated:", OUT_PATH)


if __name__ == "__main__":
    main()
