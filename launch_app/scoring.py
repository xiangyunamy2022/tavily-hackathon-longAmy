"""Weighted scoring: turns Claude's 1-5 scores into a ranked list. No model calls here."""

from __future__ import annotations

CRITERIA = {
    "demand": "Foot traffic and customer fit",
    "competition": "Room in the market (5 = little direct competition)",
    "cost": "Commercial rent level in this neighborhood (5 = cheap)",
    "feasibility": (
        "Ease of opening here: commercial zoning and storefront availability "
        "in this neighborhood (5 = easy)"
    ),
}
DEFAULT_WEIGHTS = {"demand": 35, "competition": 25, "cost": 25, "feasibility": 15}


def weighted_total(scores: dict, weights: dict) -> float:
    """Weighted average on the 1-5 scale. Weights need not sum to 100."""
    total_weight = sum(weights.get(c, 0) for c in CRITERIA)
    if total_weight <= 0:
        return 0.0
    points = sum(weights.get(c, 0) * scores[c]["score"] for c in CRITERIA)
    return points / total_weight


def rank(candidates: list[dict], weights: dict | None = None) -> list[dict]:
    """Return candidates with a `total`, best first. Ties keep their input order."""
    weights = weights or DEFAULT_WEIGHTS
    scored = [{**c, "total": weighted_total(c["scores"], weights)} for c in candidates]
    return sorted(scored, key=lambda c: c["total"], reverse=True)


def budget_totals(lines: list[dict]) -> dict:
    """Sum cited budget lines into low/high totals for one-time and monthly costs."""
    totals = {"one_time": [0.0, 0.0], "monthly": [0.0, 0.0]}
    for line in lines:
        totals[line["kind"]][0] += line["low"]
        totals[line["kind"]][1] += line["high"]
    return totals


def payback(investment: float, customers_per_day: float, spend: float, days_per_month: float,
            cost_of_goods_pct: float, monthly_costs: float) -> dict:
    """Simple payback: months of profit needed to earn back the start-up investment."""
    revenue = customers_per_day * spend * days_per_month
    profit = revenue * (1 - cost_of_goods_pct / 100) - monthly_costs
    months = investment / profit if profit > 0 and investment > 0 else None
    # Break-even: customers a day whose margin just covers the monthly costs.
    margin_per_customer_day = spend * (1 - cost_of_goods_pct / 100) * days_per_month
    break_even = monthly_costs / margin_per_customer_day if margin_per_customer_day > 0 else None
    return {"revenue": revenue, "profit": profit, "months": months,
            "visits": customers_per_day * days_per_month, "break_even_per_day": break_even}
