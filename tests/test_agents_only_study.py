"""agents_only_study.py (architect, 13 Dec): read-only agents-only vs claude_first. Fake posts and logs only."""
from __future__ import annotations

import math
from datetime import datetime, timezone

import agents_only_study as ao
import fall_diagnosis as fd

AGENT1, AGENT2, OPUS, FABLE = (fd.MEMBERS[k] for k in ("agent1", "agent2", "opus", "fable"))


def _entry(model, value):  # type: ignore[no-untyped-def]
    return {"kind": "planned", "status": "ok", "forecast_model": model, "parsed": value}


def _post(pid, resolution="yes", resolved="2026-12-08T10:00:00Z"):  # type: ignore[no-untyped-def]
    return {"id": pid, "title": f"Q{pid}", "question": {
        "type": "binary", "resolution": resolution, "actual_resolve_time": resolved,
        "cp_reveal_time": "2026-12-01T12:00:00Z", "open_time": "2026-12-01T10:00:00Z",
        "my_forecasts": {"score_data": {"spot_peer_score": 5.0},
                         "history": [{"start_time": "2026-12-01T10:05:00Z", "end_time": None}]}}}


def _log(pid, forecasts, started="2026-12-01T10:03:00+00:00", seasonal=True):  # type: ignore[no-untyped-def]
    return {"question": {"id_of_post": str(pid), "question_type": "binary"}, "submitted": True, "seasonal": seasonal,
            "started_at": started, "final_forecast": 0.6, "forecasts": forecasts, "aggregation": {"used": "claude"}}


def _mean(snapshot, values):  # type: ignore[no-untyped-def]
    return sum(values) / len(values)


def test_agents_only_value_uses_agents_then_falls_back():
    both = _log(1, [_entry(AGENT1, 0.9), _entry(AGENT2, 0.7), _entry(OPUS, 0.1), _entry(FABLE, 0.1),
                    _entry("gemini/gemini-3.6-flash", 0.0)])
    assert math.isclose(ao.agents_only_value({}, both, _mean), 0.8)
    none = _log(2, [_entry(OPUS, 0.2), _entry(FABLE, 0.4), _entry("gemini/gemini-3.6-flash", 0.9)])
    assert math.isclose(ao.agents_only_value({}, none, _mean), 0.3)  # Claude-only fallback, Flash left out
    assert ao.agents_only_value({}, _log(3, [_entry("gemini/gemini-3.6-flash", 0.9)]), _mean) is None
    assert ao._is_agent("replay/" + AGENT2) and not ao._is_agent(OPUS)


def test_fall_rows_only_since_and_add_agents_only():
    log = _log(1, [_entry(AGENT1, 0.9), _entry(AGENT2, 0.7), _entry(OPUS, 0.3), _entry(FABLE, 0.5)])
    rows = ao.fall_rows([_post(1), _post(2, resolved="2026-12-01T00:00:00Z")], {1: [log]}, combine=_mean)
    assert [r["post"] for r in rows] == [1]
    [row] = rows
    assert row["agents"] == 2 and row["era"] == "after"
    assert math.isclose(row["scores"]["agents_only"], math.log(0.8))
    assert math.isclose(row["scores"]["claude_first"], math.log(0.6))


def test_claude_era_rows_and_skips():
    records = [_log(1, [_entry(AGENT1, 0.9), _entry(OPUS, 0.5)]),
               _log(2, [_entry(OPUS, 0.5)], seasonal=False),
               _log(3, [_entry(OPUS, 0.5)], started="2026-10-01T00:00:00+00:00"),
               _log(4, [_entry("gemini/gemini-3.6-flash", 0.5)]),
               _log(5, [_entry(AGENT1, 0.5)])]
    resolutions = {"1": "Yes", "2": "no", "3": "yes", "4": "yes", "5": None}
    rows, skipped = ao.claude_era_rows(records, resolutions.get, combine=_mean)
    by = {r["post"]: r for r in rows}
    assert set(by) == {"1", "2"}
    assert math.isclose(by["1"]["agents_only"], math.log(0.9)) and math.isclose(by["1"]["claude_first"], math.log(0.7))
    assert by["2"]["agents"] == 0 and by["2"]["agents_only"] == by["2"]["claude_first"] and by["2"]["seasonal"] is False
    assert skipped == {"not Claude era": 1, "no Claude forecast": 1, "unresolved": 1, "not scorable": 0}


def _rows(diffs, agents=1):  # type: ignore[no-untyped-def]
    return [{"post": i, "type": "binary", "seasonal": True, "agents": agents, "claude": 3,
             "claude_first": -0.5, "agents_only": -0.5 + d, "submitted": -0.5} for i, d in enumerate(diffs)]


def test_rule_needs_gain_share_and_n():
    good = _rows([0.1] * 33 + [-0.05] * 27)  # n=60, share 55%, mean +0.0325
    assert ao.passes(ao.compare(good))
    assert not ao.passes(ao.compare(good[:59]))  # n < 60
    assert not ao.passes(ao.compare(_rows([0.2] * 31 + [-0.01] * 29)))  # share 51.7% < 52%
    assert not ao.passes(ao.compare(_rows([0.04] * 60 + [0.0] * 0)[:30] + _rows([-0.02] * 30)))  # mean +0.01
    ties = _rows([0.1] * 33 + [0.0] * 27)  # ties count as not better: 55%
    s = ao.compare(ties)
    assert s["ties"] == 27 and math.isclose(s["share_better"], 0.55)


def test_decide_build_only_when_all_era_passes_too():
    with_agent = _rows([0.1] * 40 + [-0.05] * 20)
    assert ao.decide(with_agent)["verdict"] == "build"
    diluted = with_agent + _rows([0.0] * 60, agents=0)  # all-era share 33%
    assert ao.decide(diluted)["verdict"].startswith("report")
    assert ao.decide(_rows([-0.1] * 70))["verdict"] == "keep claude_first"


def test_markdown_has_both_parts():
    log = _log(1, [_entry(AGENT1, 0.9), _entry(OPUS, 0.5)])
    fall = ao.fall_rows([_post(1)], {1: [log]}, combine=_mean)
    rows = _rows([0.1] * 3)
    text = ao.markdown(fall, rows, ao.decide(rows), {"unresolved": 2}, datetime(2026, 12, 13, tzinfo=timezone.utc))
    for heading in ("### Part 1", "### Part 2", "**Decision:** keep claude_first", "unresolved 2", "agents_only"):
        assert heading in text
