"""Open-bound tail floor study (architect, 19 Dec): the floor transform, scoring, LOO and the rule."""
from __future__ import annotations

import math

import pytest

import tail_floor_study as tf


def _points(cdf: list[float]) -> list[dict]:
    return [{"value": float(i), "percentile": c} for i, c in enumerate(cdf)]


def test_floor_takes_mass_from_the_inside_and_keeps_the_shape():
    points = _points([0.001, 0.25, 0.5, 0.75, 0.999])
    out = tf.apply_floor(points, open_lower=True, open_upper=True, floor=0.02)
    cdf = [p["percentile"] for p in out]
    assert cdf[0] == pytest.approx(0.02) and 1 - cdf[-1] == pytest.approx(0.02)
    # inside shares unchanged: each bucket scaled by the same factor
    scale = 0.96 / 0.998
    assert cdf[2] - cdf[1] == pytest.approx(0.25 * scale)
    assert all(b > a for a, b in zip(cdf, cdf[1:]))
    assert [p["value"] for p in out] == [p["value"] for p in points]


def test_floor_only_on_open_bounds_and_never_lowers_a_tail():
    points = _points([0.0, 0.5, 0.95])  # closed lower bound, open upper with 5% beyond
    out = tf.apply_floor(points, open_lower=False, open_upper=True, floor=0.03)
    assert [p["percentile"] for p in out] == [0.0, 0.5, 0.95]
    out = tf.apply_floor(_points([0.0, 0.5, 0.999]), open_lower=False, open_upper=True, floor=0.03)
    assert out[0]["percentile"] == 0.0 and 1 - out[-1]["percentile"] == pytest.approx(0.03)
    assert tf.apply_floor(points, True, True, 0.0) == points


def _record(post, cdf, open_lower=True, open_upper=True, kind="numeric", seasonal=True):
    return {"started_at": "2026-12-01T00:00:00+00:00", "seasonal": seasonal,
            "question": {"id_of_post": post, "question_type": kind, "open_lower_bound": open_lower,
                         "open_upper_bound": open_upper, "lower_bound": 0.0, "upper_bound": float(len(cdf) - 1)},
            "final_forecast": {"declared_percentiles": _points(cdf)}}


def test_rows_score_each_floor_and_skip_closed_or_unresolved(monkeypatch):
    import scoreboard

    monkeypatch.setattr(scoreboard, "period_of", lambda started: "since")
    records = [_record(1, [0.001, 0.5, 0.999]),  # resolves above the open upper bound
               _record(2, [0.001, 0.5, 0.999]),  # inside
               _record(3, [0.0, 0.5, 1.0], open_lower=False, open_upper=False),  # no open bound: not counted
               _record(4, [0.001, 0.5, 0.999])]  # unresolved
    resolutions = {1: "above_upper_bound", 2: "1.5", 4: None}
    rows, skipped = tf.question_rows(records, resolutions.get)
    assert [r["post"] for r in rows] == [1, 2] and skipped["unresolved"] == 1
    above, inside = rows
    assert above["outside"] == "above" and above["scores"][0.0] == pytest.approx(math.log(0.001))
    assert above["scores"][0.03] == pytest.approx(math.log(0.03))
    assert inside["scores"][0.0] == pytest.approx(math.log(0.499))
    assert inside["scores"][0.03] == pytest.approx(math.log(0.499 * 0.94 / 0.998))


def _row(scores):
    return {"post": 0, "type": "numeric", "seasonal": True, "open": "both", "outside": "",
            "scores": dict(zip(tf.FLOORS, scores))}


def test_rule_no_change_when_the_floor_only_costs():
    rows = [_row([-1.0, -1.01, -1.02, -1.03]) for _ in range(50)]
    d = tf.decide(rows)
    assert d["best"] == 0.0 and d["verdict"] == "no change" and d["loo_gain"] == pytest.approx(0.0)


def test_rule_builds_when_loo_gain_beats_two_hundredths():
    rows = [_row([-1.0, -1.01, -1.02, -1.03]) for _ in range(90)]
    rows += [_row([-6.9, -4.6, -3.9, -3.5]) for _ in range(10)]  # rare big losses past the bound
    d = tf.decide(rows)
    # means: current -1.59, 3%: -1.277 -> best 3%; LOO picks 3% everywhere
    assert d["best"] == 0.03 and d["loo_picks"][0.03] == 100
    assert d["loo_gain"] > tf.MIN_GAIN and d["verdict"] == "build a 3% floor"


def test_rule_no_change_when_one_question_carries_it():
    # One huge loss makes the floor look good in-sample; leaving it out removes the reason.
    rows = [_row([-1.0, -1.004, -1.008, -1.012]) for _ in range(99)] + [_row([-9.0, -4.6, -3.9, -3.5])]
    d = tf.decide(rows)
    assert d["loo_gain"] <= tf.MIN_GAIN and d["verdict"] == "no change"


def test_markdown_has_the_decision():
    rows = [_row([-1.0, -1.01, -1.02, -1.03]) for _ in range(5)]
    from datetime import datetime, timezone

    text = tf.markdown(rows, tf.decide(rows), {"unresolved": 0}, datetime(2026, 12, 19, tzinfo=timezone.utc))
    assert "**Decision:** no change" in text and "Leave-one-out" in text
