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
