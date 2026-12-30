"""Five safety checks for the Konni.39 decision tool.

Run from the repository root with:  python -m pytest tests/test_guardrails.py -v

Checks 1-3 read the real project files.
Checks 4-5 use small synthetic boundary cases to unit-test exact shelf, budget,
and expiry edge conditions independently of store quotes.
"""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CLEAN_CSV = ROOT / "data" / "clean" / "sapo_clean.csv"
ORDERS_CSV = ROOT / "data" / "clean" / "sapo_orders_summary.csv"
FIXED_COSTS_JSON = ROOT / "data" / "fixed_costs_config.json"

# Default trial limits agreed with the store owner (editable in the advisor).
DEFAULT_CAPS = {"chilled": 2, "ac": 2, "dry": 4}
DEFAULT_BUDGET_VND = 3_500_000


# --- Rule helpers for checks 4 and 5 ---------------------------------------

def is_portfolio_feasible(items, caps, budget):
    """Return True only if the mix fits every shelf limit and the budget."""
    used = {shelf: 0 for shelf in caps}
    for item in items:
        if item["shelf"] not in caps:
            return False  # unknown storage type: do not guess
        used[item["shelf"]] += 1
    fits_shelves = all(used[shelf] <= caps[shelf] for shelf in caps)
    fits_budget = sum(item["batch_cost_vnd"] for item in items) <= budget
    return fits_shelves and fits_budget


def screen_candidate(item):
    """Return 'NO_GO' for no demand, spoilage risk or no profit, else 'PASS'."""
    demand = item["est_weekly_demand_units"]
    if demand <= 0:  # must come first, otherwise we divide by zero below
        return "NO_GO"
    days_to_sell_batch = 7 * item["moq_units"] / demand
    if days_to_sell_batch > item["shelf_life_days"]:
        return "NO_GO"
    if item["net_contribution_vnd"] <= 0:
        return "NO_GO"
    return "PASS"


def make_items(shelf, count, batch_cost_vnd=100_000):
    return [{"shelf": shelf, "batch_cost_vnd": batch_cost_vnd} for _ in range(count)]


def make_candidate(**changes):
    """A healthy candidate: 20 units at 10 per week sell in 14 days."""
    candidate = {
        "est_weekly_demand_units": 10,
        "moq_units": 20,
        "shelf_life_days": 30,
        "net_contribution_vnd": 50_000,
    }
    candidate.update(changes)
    return candidate


# --- The five checks -------------------------------------------------------

def test_1_no_customer_personal_data():
    df = pd.read_csv(CLEAN_CSV, encoding="utf-8-sig")
    banned = ("name", "phone", "email", "khach", "thoai")
    leaks = [
        col for col in df.columns
        if col != "staff_name"
        and not col.startswith("product_name_")
        and any(word in col.lower() for word in banned)
    ]
    assert leaks == [], f"Possible personal data columns: {leaks}"

    staff_ok = df["staff_name"].astype(str).str.match(r"^(Staff_\d{2}|Unknown)$")
    assert staff_ok.all(), "A staff name is not anonymised"


def test_2_revenue_and_profit_add_up():
    lines = pd.read_csv(CLEAN_CSV, encoding="utf-8-sig")
    orders = pd.read_csv(ORDERS_CSV, encoding="utf-8-sig")

    gap = abs(lines["line_net_vnd"].sum() - orders["order_total_vnd"].sum())
    assert gap <= 1, (
        f"Line sales and order totals differ by {gap:,.0f} VND "
        f"({lines['order_id'].nunique()} orders in the line file, "
        f"{len(orders)} in the order file)"
    )

    expected_profit = lines["line_net_vnd"] - lines["line_cost_vnd"]
    assert ((lines["line_gross_profit_vnd"] - expected_profit).abs() <= 1).all()


def test_3_salary_counted_once_and_software_is_free():
    cfg = json.loads(FIXED_COSTS_JSON.read_text(encoding="utf-8-sig"))
    costs = cfg["monthly_fixed_cost_scenarios_vnd"]
    assert costs["software_subscription_A"]["amount_vnd"] == 0

    sc = costs["scenarios"]["cash_steady_state_30d"]
    assert sc["payroll_vnd"] > 0
    assert sc["payroll_vnd"] + sc["utilities_vnd"] + sc["rent_vnd"] == sc["total_F_vnd"]


def test_4_shelf_and_budget_limits():
    full_mix = make_items("chilled", 2) + make_items("ac", 2) + make_items("dry", 4)
    assert is_portfolio_feasible(full_mix, DEFAULT_CAPS, DEFAULT_BUDGET_VND)

    # One product too many on each shelf type must be refused.
    for shelf, limit in DEFAULT_CAPS.items():
        too_many = make_items(shelf, limit + 1)
        assert not is_portfolio_feasible(too_many, DEFAULT_CAPS, DEFAULT_BUDGET_VND)

    # Exactly on budget is fine, 1 VND over is not.
    on_budget = make_items("dry", 1, DEFAULT_BUDGET_VND)
    over_budget = make_items("dry", 1, DEFAULT_BUDGET_VND + 1)
    assert is_portfolio_feasible(on_budget, DEFAULT_CAPS, DEFAULT_BUDGET_VND)
    assert not is_portfolio_feasible(over_budget, DEFAULT_CAPS, DEFAULT_BUDGET_VND)


def test_5_no_demand_spoilage_and_loss_are_rejected():
    assert screen_candidate(make_candidate()) == "PASS"

    assert screen_candidate(make_candidate(est_weekly_demand_units=0)) == "NO_GO"
    assert screen_candidate(make_candidate(est_weekly_demand_units=-1)) == "NO_GO"

    # The batch needs 14 days to sell: 14 days of shelf life is enough, 13 is not.
    assert screen_candidate(make_candidate(shelf_life_days=14)) == "PASS"
    assert screen_candidate(make_candidate(shelf_life_days=13)) == "NO_GO"

    assert screen_candidate(make_candidate(net_contribution_vnd=0)) == "NO_GO"
    assert screen_candidate(make_candidate(net_contribution_vnd=-1)) == "NO_GO"


if __name__ == "__main__":
    for _fn in (
        test_1_no_customer_personal_data,
        test_2_revenue_and_profit_add_up,
        test_3_salary_counted_once_and_software_is_free,
        test_4_shelf_and_budget_limits,
        test_5_no_demand_spoilage_and_loss_are_rejected,
    ):
        _fn()
        print(f"PASS: {_fn.__name__}")
    print("ALL 5 PARTNER GUARDRAIL CHECKS PASSED.")
