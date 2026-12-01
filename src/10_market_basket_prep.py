"""Chronological Train/Test Market Basket Analysis prototype using mlxtend.

Strictly enforces anti-leakage rules:
1. Sorts orders chronologically by (order_datetime, order_id).
2. Splits distinct orders into Train (first 75%) and Test (last 25%).
3. Mines FP-Growth itemsets and association rules on Train orders ONLY.
4. Enriches rules with Train-only deterministic unit margins.
5. Evaluates out-of-time holdout confidence and lift on Test orders.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from mlxtend.frequent_patterns import association_rules, fpgrowth
from mlxtend.preprocessing import TransactionEncoder


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CLEAN_DATA_PATH = PROJECT_ROOT / "data" / "clean" / "sapo_clean.csv"
MODELS_DIR = PROJECT_ROOT / "models"


def split_orders_chronologically(
    df: pd.DataFrame, train_frac: float = 0.75
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Split line-item dataframe into Train and Test at the order level chronologically."""
    df = df.copy()
    df["order_datetime"] = pd.to_datetime(df["order_datetime"])

    order_times = (
        df.groupby("order_id", as_index=False)["order_datetime"]
        .min()
        .sort_values(["order_datetime", "order_id"], kind="mergesort")
        .reset_index(drop=True)
    )
    n_orders = len(order_times)
    cutoff_idx = int(n_orders * train_frac)

    train_ids = set(order_times.iloc[:cutoff_idx]["order_id"])
    test_ids = set(order_times.iloc[cutoff_idx:]["order_id"])

    train_df = df[df["order_id"].isin(train_ids)].copy()
    test_df = df[df["order_id"].isin(test_ids)].copy()

    split_meta = {
        "total_orders": int(n_orders),
        "train_orders": int(len(train_ids)),
        "test_orders": int(len(test_ids)),
        "train_start": str(order_times.iloc[0]["order_datetime"]),
        "train_end": str(order_times.iloc[cutoff_idx - 1]["order_datetime"]),
        "test_start": str(order_times.iloc[cutoff_idx]["order_datetime"]),
        "test_end": str(order_times.iloc[-1]["order_datetime"]),
        "train_lines": int(len(train_df)),
        "test_lines": int(len(test_df)),
        "train_missing_sku_lines": int((train_df["sku"] == "MISSING_SKU").sum()),
        "test_missing_sku_lines": int((test_df["sku"] == "MISSING_SKU").sum()),
    }
    return train_df, test_df, split_meta


def build_baskets(df: pd.DataFrame, item_col: str = "product_name_en") -> list[list[str]]:
    """Convert order lines (excluding MISSING_SKU) into unique-item transaction lists."""
    valid = df[df["sku"] != "MISSING_SKU"].copy()
    grouped = valid.groupby("order_id")[item_col].apply(
        lambda s: sorted(set(str(x).strip() for x in s if pd.notna(x)))
    )
    return [items for items in grouped.tolist() if len(items) > 0]


def compute_train_item_margins(
    train_df: pd.DataFrame, item_col: str = "product_name_en"
) -> dict[str, float]:
    """Compute Train-only average unit gross profit (VND) per item/category."""
    valid = train_df[
        (train_df["sku"] != "MISSING_SKU")
        & (train_df["cost_status"] != "Estimated_Category_Median")
        & (train_df["quantity"] > 0)
        & pd.notna(train_df["line_gross_profit_vnd"])
    ].copy()
    valid["unit_gp_vnd"] = valid["line_gross_profit_vnd"] / valid["quantity"]
    return valid.groupby(item_col)["unit_gp_vnd"].mean().to_dict()


def evaluate_rule_on_test(
    antecedent: frozenset[str],
    consequent: frozenset[str],
    test_baskets: list[set[str]],
) -> dict[str, float | int | None]:
    """Measure out-of-time support, confidence, and lift of a Train rule on Test baskets."""
    n_test = len(test_baskets)
    if n_test == 0:
        return {
            "test_antecedent_orders": 0,
            "test_both_orders": 0,
            "test_confidence": None,
            "test_lift": None,
        }

    ant_count = sum(1 for b in test_baskets if antecedent.issubset(b))
    con_count = sum(1 for b in test_baskets if consequent.issubset(b))
    both_count = sum(
        1 for b in test_baskets if antecedent.issubset(b) and consequent.issubset(b)
    )

    test_conf = (both_count / ant_count) if ant_count > 0 else None
    con_supp = con_count / n_test
    test_lift = (test_conf / con_supp) if (test_conf is not None and con_supp > 0) else None

    return {
        "test_antecedent_orders": int(ant_count),
        "test_both_orders": int(both_count),
        "test_confidence": round(float(test_conf), 4) if test_conf is not None else None,
        "test_lift": round(float(test_lift), 4) if test_lift is not None else None,
    }


def mine_scope_rules(
    scope_name: str,
    train_baskets: list[list[str]],
    test_baskets: list[list[str]],
    item_margins: dict[str, float],
    min_support: float,
    min_confidence: float,
    min_lift: float = 1.2,
) -> pd.DataFrame:
    """Run FP-Growth + association_rules on Train baskets and validate on Test."""
    if len(train_baskets) < 10:
        return pd.DataFrame()

    te = TransactionEncoder()
    te_ary = te.fit(train_baskets).transform(train_baskets)
    ohe_df = pd.DataFrame(te_ary, columns=te.columns_)

    freq_items = fpgrowth(
        ohe_df, min_support=min_support, use_colnames=True, max_len=3
    )
    if freq_items.empty or (freq_items["itemsets"].apply(len) >= 2).sum() == 0:
        return pd.DataFrame()

    rules = association_rules(
        freq_items, metric="confidence", min_threshold=min_confidence
    )
    if rules.empty:
        return pd.DataFrame()

    rules = rules[rules["lift"] >= min_lift].copy()
    if rules.empty:
        return pd.DataFrame()

    test_sets = [set(b) for b in test_baskets]
    rows = []
    for _, row in rules.iterrows():
        ant = row["antecedents"]
        con = row["consequents"]
        test_eval = evaluate_rule_on_test(ant, con, test_sets)

        bundle_items = sorted(ant | con)
        bundle_margin = sum(item_margins.get(item, 0.0) for item in bundle_items)
        con_margin = sum(item_margins.get(item, 0.0) for item in con)

        rows.append(
            {
                "scope": scope_name,
                "antecedents": " + ".join(sorted(ant)),
                "consequents": " + ".join(sorted(con)),
                "train_baskets": int(len(train_baskets)),
                "train_support": round(float(row["support"]), 4),
                "train_confidence": round(float(row["confidence"]), 4),
                "train_lift": round(float(row["lift"]), 4),
                "train_bundle_unit_gp_vnd": round(float(bundle_margin), 0),
                "train_consequent_unit_gp_vnd": round(float(con_margin), 0),
                "test_baskets": int(len(test_baskets)),
                **test_eval,
            }
        )

    out_df = pd.DataFrame(rows)
    return out_df.sort_values(
        ["train_lift", "train_support", "train_confidence", "antecedents", "consequents"],
        ascending=[False, False, False, True, True],
    ).reset_index(drop=True)


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(CLEAN_DATA_PATH)

    train_df, test_df, split_meta = split_orders_chronologically(df, train_frac=0.75)

    sku_margins = compute_train_item_margins(train_df, item_col="product_name_en")
    cat_margins = compute_train_item_margins(train_df, item_col="category_en")

    ru_train_df = train_df[train_df["customer_segment"] == "Russian"]
    ru_test_df = test_df[test_df["customer_segment"] == "Russian"]

    scopes = [
        ("All_Orders_SKU", train_df, test_df, "product_name_en", sku_margins, 0.004, 0.20, 1.5),
        ("Russian_Segment_SKU", ru_train_df, ru_test_df, "product_name_en", sku_margins, 0.005, 0.20, 1.5),
        ("All_Orders_Category", train_df, test_df, "category_en", cat_margins, 0.02, 0.20, 1.1),
        ("Russian_Segment_Category", ru_train_df, ru_test_df, "category_en", cat_margins, 0.02, 0.20, 1.1),
    ]

    rule_frames = []
    scope_stats: dict[str, dict[str, Any]] = {}

    for name, tr_df, te_df, col, margins, m_sup, m_conf, m_lift in scopes:
        tr_baskets = build_baskets(tr_df, item_col=col)
        te_baskets = build_baskets(te_df, item_col=col)
        rules_df = mine_scope_rules(
            scope_name=name,
            train_baskets=tr_baskets,
            test_baskets=te_baskets,
            item_margins=margins,
            min_support=m_sup,
            min_confidence=m_conf,
            min_lift=m_lift,
        )
        if not rules_df.empty:
            rule_frames.append(rules_df)

        top_records = (
            rules_df.head(5)
            .astype(object)
            .where(pd.notna(rules_df.head(5)), None)
            .to_dict(orient="records")
            if not rules_df.empty
            else []
        )

        scope_stats[name] = {
            "train_nonempty_baskets": len(tr_baskets),
            "train_multi_item_baskets": sum(1 for b in tr_baskets if len(b) >= 2),
            "test_nonempty_baskets": len(te_baskets),
            "rules_count": int(len(rules_df)),
            "top_rules": top_records,
        }

    combined = pd.concat(rule_frames, ignore_index=True) if rule_frames else pd.DataFrame()
    rules_path = MODELS_DIR / "basket_rules_train_preview.csv"
    combined.to_csv(rules_path, index=False)

    summary = {
        "split_meta": split_meta,
        "scopes": scope_stats,
        "total_rules_saved": int(len(combined)),
    }
    summary_path = MODELS_DIR / "basket_summary_metrics.json"
    summary_path.write_text(json.dumps(summary, indent=2, allow_nan=False), encoding="utf-8")

    print("=== Chronological Split ===")
    print(json.dumps(split_meta, indent=2))
    for name, st in scope_stats.items():
        print(
            f"{name}: Train baskets={st['train_nonempty_baskets']} "
            f"(multi-item={st['train_multi_item_baskets']}), "
            f"Test baskets={st['test_nonempty_baskets']}, Rules={st['rules_count']}"
        )
    if not combined.empty:
        print("\nTop Rules Preview (per scope):")
        print(
            combined.groupby("scope").head(4)[
                [
                    "scope",
                    "antecedents",
                    "consequents",
                    "train_support",
                    "train_confidence",
                    "train_lift",
                    "test_confidence",
                    "test_lift",
                    "train_bundle_unit_gp_vnd",
                ]
            ].to_string(index=False)
        )


if __name__ == "__main__":
    main()
