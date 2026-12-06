"""
Numeric / discrete 10-90% coverage (architect, 6 Dec; Tier A, monitor only).

On Claude-era resolved numeric + discrete questions (Fall + MiniBench; the
latest submitted log started at or after scoreboard.FRONTIER_SWITCH_ON): where
the outcome fell on the forecast we submitted (calibration.cdf_at_outcome):
below our 10th percentile, inside 10-90%, or above our 90th. A well-calibrated
forecast has about 80% inside.

Every Scoreboard run (Mondays 06:30 UTC and the scheduled report days) saves
the counts to fall26-data status/numeric_coverage.json; the Monday health
check shows one line in "Our standing (Mondays)". Counts and shares only,
never forecasts or outcomes.
"""
from __future__ import annotations

from typing import Any, Callable, Iterable

STATUS_PATH = "status/numeric_coverage.json"
TYPES = ("numeric", "discrete")
LOW, HIGH = 0.10, 0.90
TARGET = 0.80


def rows(records: Iterable[dict], resolution_of: Callable[[Any], str | None]) -> list[dict]:
    """{"post", "type", "where"} per Claude-era resolved numeric/discrete question."""
    from calibration import cdf_at_outcome, where
    from scoreboard import period_of

    out = []
    for record in records:
        question = record.get("question") or {}
        kind = question.get("question_type")
        if kind not in TYPES or period_of(record.get("started_at")) != "since":
            continue
        resolution = resolution_of(question.get("id_of_post"))
        if not resolution:
            continue
        level = cdf_at_outcome(record.get("final_forecast"), resolution)
        if level is None:
            continue
        out.append({"post": question.get("id_of_post"), "type": kind, "where": where(level, LOW, HIGH)})
    return out


def _counts(items: list[dict]) -> dict:
    n = len(items)
    counts = {key: sum(r["where"] == key for r in items) for key in ("below", "inside", "above")}
    return {"questions": n, **counts, "inside_share": counts["inside"] / n if n else None}


def result(table: list[dict]) -> dict:
    return {**_counts(table), "by_type": {kind: _counts([r for r in table if r["type"] == kind]) for kind in TYPES}}


def health_line(status: dict | None) -> str:
    """One public line: counts and shares only."""
    if not status or not status.get("questions"):
        return "Numeric/discrete 10-90% coverage (Claude era): not checked yet (the Scoreboard writes it)"
    n, inside = status["questions"], status["inside"]
    parts = [f"{kind} {c['inside']}/{c['questions']}" for kind, c in (status.get("by_type") or {}).items() if c.get("questions")]
    return (f"Numeric/discrete 10-90% coverage (Claude era): {inside} of {n} inside ({inside / n:.0%}; target ~{TARGET:.0%}); "
            f"below our 10%: {status['below']}, above our 90%: {status['above']}"
            + (f" ({', '.join(parts)})" if parts else "") + f" (checked {str(status.get('checked_at', ''))[:10]})")
