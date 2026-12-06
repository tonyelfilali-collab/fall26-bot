"""width_study.py (architect, 6 Dec, pre-registered rule). Pure functions only, fake data."""
from __future__ import annotations

import numpy as np

import width_study as ws


def test_spread_doubles_distance_from_median():
    grid = np.linspace(0, 1, 201)
    cdf = np.clip((grid - 0.4) / 0.2, 0, 1)  # uniform on [0.4, 0.6], median 0.5
    wide = ws.spread_cdf(cdf, 2.0)
    assert np.isclose(np.interp(0.5, grid, wide), 0.5)
    assert np.isclose(np.interp(0.3, grid, wide), 0.0, atol=1e-9) and np.isclose(np.interp(0.7, grid, wide), 1.0)
    assert np.isclose(np.interp(0.4, grid, wide), 0.25)  # was 0.0 at 0.4: now on the ramp
    assert np.array_equal(ws.spread_cdf(cdf, 1.0), cdf)


def test_spread_pushes_mass_past_the_bound_into_the_edge():
    grid = np.linspace(0, 1, 201)
    cdf = np.clip((grid - 0.0) / 0.2, 0, 1)  # all mass in [0, 0.2], median 0.1
    wide = ws.spread_cdf(cdf, 2.0)
    assert wide[0] > 0.2  # what was stretched below the lower bound sits at the edge


def test_loo_picks_by_the_other_questions():
    scores = [{"x": 0.0, "y": 1.0}, {"x": 0.0, "y": 1.0}, {"x": 5.0, "y": 0.0}]
    values, picks = ws.loo(scores, ["x", "y"])
    # Q1/Q2: others favour x (5 vs 1) -> x; Q3: others favour y (2 vs 0) -> y.
    assert values == [0.0, 0.0, 0.0] and picks == {"x": 2, "y": 1}


def _rows(diffs):  # type: ignore[no-untyped-def]
    rows = []
    for d in diffs:
        s = {name: -2.0 for name in ws.variants()}
        for name in s:
            if name != "A":
                s[name] = -2.0 + d
        rows.append({"type": "numeric", "scores": s})
    return rows


def test_rule_needs_gain_and_share():
    assert ws.decide(_rows([0.1] * 6 + [-0.01] * 4))["winner"] is not None  # +0.056/q, 60% better
    assert ws.decide(_rows([0.5] * 5 + [-0.01] * 5))["winner"] is None  # 50% better: fails the share
    assert ws.decide(_rows([0.02] * 10))["winner"] is None  # 100% better but +0.02/q: fails the gain
