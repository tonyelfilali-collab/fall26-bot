"""numeric_coverage.py (architect, 6 Dec): 10-90% coverage on Claude-era numeric/discrete. Fake logs only."""
from __future__ import annotations

import health_check
import numeric_coverage as nc

CDF = {"declared_percentiles": [{"value": float(v), "percentile": p} for v, p in
                                [(0, 0.0), (10, 0.1), (50, 0.5), (90, 0.9), (100, 1.0)]]}


def _record(post, kind="numeric", started="2026-11-20T10:00:00+00:00"):  # type: ignore[no-untyped-def]
    return {"question": {"id_of_post": post, "question_type": kind}, "started_at": started, "final_forecast": CDF}


def test_rows_and_result():
    records = [_record(1), _record(2), _record(3, "discrete"), _record(4, started="2026-10-01T00:00:00+00:00"),
               _record(5, "binary"), _record(6)]
    outcomes = {1: "50", 2: "5", 3: "95", 6: None}
    table = nc.rows(records, outcomes.get)
    assert [(r["post"], r["where"]) for r in table] == [(1, "inside"), (2, "below"), (3, "above")]
    status = nc.result(table)
    assert (status["questions"], status["inside"], status["below"], status["above"]) == (3, 1, 1, 1)
    assert status["by_type"]["discrete"]["above"] == 1


def test_health_line_counts_only():
    status = {**nc.result([{"type": "numeric", "where": "inside"}] * 8 + [{"type": "discrete", "where": "below"}] * 2),
              "checked_at": "2026-12-07T06:31:00+00:00"}
    line = nc.health_line(status)
    assert line == ("Numeric/discrete 10-90% coverage (Claude era): 8 of 10 inside (80%; target ~80%); "
                    "below our 10%: 2, above our 90%: 0 (numeric 8/8, discrete 0/2) (checked 2026-12-07)")
    assert "not checked yet" in nc.health_line(None)


def test_monday_health_adds_the_line_and_never_goes_red():
    report = health_check.Report()
    health_check.add_coverage(report, load=lambda: None)
    def boom():  # type: ignore[no-untyped-def]
        raise RuntimeError("x")
    health_check.add_coverage(report, load=boom)
    assert report.standings[0].startswith("- Numeric/discrete 10-90% coverage (Claude era): not checked yet")
    assert report.standings[1] == "- Numeric/discrete 10-90% coverage: unavailable (RuntimeError)"
    assert report.red == [] and report.warnings == []
