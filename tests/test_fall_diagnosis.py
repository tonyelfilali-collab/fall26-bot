"""fall_diagnosis.py (architect, 6 Dec): read-only per-question diagnosis. Fake posts and logs only."""
from __future__ import annotations

import math
from datetime import datetime, timezone

import fall_diagnosis as fd

AGENT1, AGENT2, OPUS, FABLE = (fd.MEMBERS[k] for k in ("agent1", "agent2", "opus", "fable"))


def _entry(model, value):  # type: ignore[no-untyped-def]
    return {"kind": "planned", "status": "ok", "forecast_model": model, "parsed": value}


def _post(pid, kind="binary", resolution="yes", peer=-10.0, resolved="2026-12-01T10:00:00Z"):  # type: ignore[no-untyped-def]
    return {"id": pid, "title": f"Q{pid}", "question": {
        "type": kind, "resolution": resolution, "actual_resolve_time": resolved,
        "cp_reveal_time": "2026-11-20T12:00:00Z", "open_time": "2026-11-20T10:00:00Z",
        "my_forecasts": {"score_data": {"spot_peer_score": peer},
                         "history": [{"start_time": "2026-11-20T10:05:00Z", "end_time": None}]}}}


def _log(pid, final, forecasts, started="2026-11-20T10:03:00+00:00", used="claude"):  # type: ignore[no-untyped-def]
    return {"question": {"id_of_post": str(pid), "question_type": "binary"}, "submitted": True,
            "started_at": started, "final_forecast": final, "forecasts": forecasts,
            "aggregation": {"used": used}}


def _median(snapshot, values):  # type: ignore[no-untyped-def]
    return sorted(values)[len(values) // 2]


def test_row_scores_each_member_and_claude_first():
    log = _log(1, 0.6, [_entry(AGENT1, 0.9), _entry(AGENT2, 0.5), _entry(OPUS, 0.6), _entry(FABLE, 0.7),
                        _entry("gemini/gemini-3.6-flash", 0.2)])
    [row] = fd.build_rows([_post(1)], {1: [log]}, combine=_median)
    assert row["era"] == "after" and row["batch"] is True and row["peer"] == -10.0
    assert math.isclose(row["scores"]["submitted"], math.log(0.6))
    assert math.isclose(row["scores"]["agent1"], math.log(0.9))
    assert math.isclose(row["scores"]["claude_first"], math.log(0.7))  # median of the 4 Claude only
    assert row["lineup"] == "claude: claude-opus-5-5-agent, claude-opus-5-5-agent2, claude-opus-5-5, claude-fable-5-2, gemini-3.6-flash"
    assert row["hint"] == "we gave 60% to what happened (yes)"


def test_before_era_no_log_and_annulled():
    old = _post(2, resolution="no", resolved="2026-11-01T00:00:00Z")
    old["question"]["open_time"] = "2026-10-01T00:00:00Z"
    annulled = _post(3, resolution="annulled")
    rows = {r["post"]: r for r in fd.build_rows([old, annulled], {}, combine=_median)}
    assert rows[2]["era"] == "before" and rows[2]["lineup"] == "no log" and rows[2]["scores"] == {}
    assert rows[2]["batch"] is False
    assert rows[3]["resolution"] is None


def test_member_vs_submitted_counts_wins():
    rows = [{"type": "binary", "era": "after", "scores": {"submitted": -1.0, "agent1": -0.5}},
            {"type": "binary", "era": "after", "scores": {"submitted": -0.2, "agent1": -0.4}},
            {"type": "numeric", "era": "after", "scores": {"submitted": -3.0, "agent1": -2.0}}]
    stats = fd.member_vs_submitted(rows, "agent1")
    assert stats["all"]["n"] == 3 and stats["all"]["member_wins"] == 2 and stats["all"]["submitted_wins"] == 1
    assert math.isclose(stats["binary"]["mean_diff"], (0.5 - 0.2) / 2)
    assert stats["multiple_choice"]["n"] == 0


def test_markdown_has_every_section():
    log = _log(1, 0.6, [_entry(AGENT1, 0.9)])
    rows = fd.build_rows([_post(1), _post(2, resolution="no", peer=-50.0)], {1: [log]}, combine=_median)
    text = fd.markdown(rows, datetime(2026, 12, 6, tzinfo=timezone.utc))
    for heading in ("### Totals by era", "### Claude members alone vs submitted", "### 10 biggest losses", "### Every question"):
        assert heading in text
    assert rows[0]["post"] == 2  # worst first


def test_numeric_hint_and_tail():
    final = {"declared_percentiles": [{"value": 0.0, "percentile": 0.01}, {"value": 5.0, "percentile": 0.5},
                                      {"value": 10.0, "percentile": 0.99}]}
    assert fd.outcome_hint("numeric", final, "6") == "outcome 6 at our CDF 50%"
    assert fd.outcome_hint("numeric", final, "above_upper_bound") == "outcome above upper bound; our mass there 1.0%"
