"""
Open-bound tail floor study (architect, 19 Dec; pre-registered rule; read-only, Tier A).
Every Claude-era resolved numeric/discrete question with an open bound (the
Scoreboard's latest submitted log per question, as numeric_coverage.open_bound_rows):
the submitted CDF re-scored with a minimum mass beyond each OPEN bound of 1% / 2% /
3%, taken from the inside proportionally (the inside shape and the other tail
unchanged; a tail already above the floor is left as it is).
Pre-registered rule (written before the numbers were seen; the mean only): pick the
floor by leave-one-out (for each question, the candidate - none, 1%, 2%, 3% - with
the best mean log score on the OTHER questions); build the best floor if the LOO
mean beats the current submitted forecast by more than +0.02 per question; else no
change.
The tables go to fall26-data reviews/ only; the job log shows counts and the path only.

    poetry run python tail_floor_study.py
"""
from __future__ import annotations

import json
import os
import statistics
import sys
from datetime import datetime, timezone
from typing import Any, Callable

FLOORS = (0.0, 0.01, 0.02, 0.03)  # 0.0 = the current submitted forecast
MIN_GAIN = 0.02
TYPES = ("numeric", "discrete")
EPS = 1e-12


def apply_floor(points: list[dict], open_lower: bool, open_upper: bool, floor: float) -> list[dict]:
    """The declared CDF with at least `floor` beyond each open bound, taken from the
    inside proportionally. Points are {"value", "percentile"} in value order."""
    if floor <= 0 or len(points) < 2:
        return [dict(p) for p in points]
    cdf = [float(p["percentile"]) for p in points]
    below, above = cdf[0], 1.0 - cdf[-1]
    new_below = max(below, floor) if open_lower else below
    new_above = max(above, floor) if open_upper else above
    inside, new_inside = cdf[-1] - cdf[0], 1.0 - new_below - new_above
    if inside <= EPS or new_inside <= EPS:
        return [dict(p) for p in points]
    scale = new_inside / inside
    return [{**p, "percentile": new_below + (c - cdf[0]) * scale} for p, c in zip(points, cdf)]


def question_rows(records: list[dict], resolution_of: Callable[[Any], str | None]) -> tuple[list[dict], dict]:
    """One row per question: its log score under each floor."""
    from numeric_coverage import _beyond
    from scoreboard import numeric_score, period_of

    rows, skipped = [], {"unresolved": 0, "no forecast": 0, "not scorable": 0}
    for record in records:
        question = record.get("question") or {}
        if question.get("question_type") not in TYPES or period_of(record.get("started_at")) != "since":
            continue
        open_lower, open_upper = bool(question.get("open_lower_bound")), bool(question.get("open_upper_bound"))
        if not (open_lower or open_upper):
            continue
        resolution = resolution_of(question.get("id_of_post"))
        if not resolution or str(resolution).lower() in ("annulled", "ambiguous"):
            skipped["unresolved"] += 1
            continue
        points = (record.get("final_forecast") or {}).get("declared_percentiles") or []
        if len(points) < 2:
            skipped["no forecast"] += 1
            continue
        side = _beyond(question, str(resolution))
        scored = str(resolution) if side is None else {"below": "below_lower_bound", "above": "above_upper_bound"}[side]
        scores = {}
        for floor in FLOORS:
            score = numeric_score({"declared_percentiles": apply_floor(points, open_lower, open_upper, floor)}, scored)
            scores[floor] = score
        if any(s is None for s in scores.values()):
            skipped["not scorable"] += 1
            continue
        rows.append({"post": question.get("id_of_post"), "type": question.get("question_type"),
                     "seasonal": bool(record.get("seasonal")), "open": "both" if open_lower and open_upper else
                     ("lower" if open_lower else "upper"), "outside": side or "", "scores": scores})
    return rows, skipped


def _mean(values: list[float]) -> float:
    return statistics.mean(values) if values else 0.0


def loo(rows: list[dict]) -> dict[str, Any]:
    """For each question, the floor with the best mean on the others (ties: the
    smaller floor); its score on the left-out question."""
    n = len(rows)
    totals = {f: sum(r["scores"][f] for r in rows) for f in FLOORS}
    picks, scores = [], []
    for r in rows:
        means = {f: (totals[f] - r["scores"][f]) / (n - 1) for f in FLOORS} if n > 1 else {f: 0.0 for f in FLOORS}
        pick = max(FLOORS, key=lambda f: (round(means[f], 12), -f))
        picks.append(pick)
        scores.append(r["scores"][pick])
    return {"mean": _mean(scores), "picks": {f: picks.count(f) for f in FLOORS}}


def decide(rows: list[dict]) -> dict[str, Any]:
    current = _mean([r["scores"][0.0] for r in rows])
    means = {f: _mean([r["scores"][f] for r in rows]) for f in FLOORS}
    best = max(FLOORS, key=lambda f: (round(means[f], 12), -f))
    out = loo(rows)
    gain = out["mean"] - current
    build = bool(rows) and best > 0 and gain > MIN_GAIN
    return {"n": len(rows), "current": current, "means": means, "best": best, "loo_mean": out["mean"],
            "loo_gain": gain, "loo_picks": out["picks"], "verdict": f"build a {best:.0%} floor" if build else "no change"}


def _pct(floor: float) -> str:
    return "current" if floor == 0 else f"{floor:.0%} floor"


def table(rows: list[dict]) -> list[str]:
    lines = ["| Group | n | " + " | ".join(f"{_pct(f)} mean" for f in FLOORS) + " | " +
             " | ".join(f"{_pct(f)} better-worse" for f in FLOORS[1:]) + " |",
             "|---|---|" + "---|" * (2 * len(FLOORS) - 1)]
    groups = [("all", rows), ("outcome past the open bound", [r for r in rows if r["outside"]]),
              ("outcome inside", [r for r in rows if not r["outside"]])]
    groups += [(kind, [r for r in rows if r["type"] == kind]) for kind in TYPES]
    groups += [("seasonal", [r for r in rows if r["seasonal"]]), ("MiniBench", [r for r in rows if not r["seasonal"]])]
    for name, group in groups:
        means = " | ".join(f"{_mean([r['scores'][f] for r in group]):+.3f}" for f in FLOORS)
        counts = " | ".join(
            f"{sum(r['scores'][f] > r['scores'][0.0] + EPS for r in group)}-"
            f"{sum(r['scores'][f] < r['scores'][0.0] - EPS for r in group)}" for f in FLOORS[1:])
        lines.append(f"| {name} | {len(group)} | {means} | {counts} |")
    return lines


def markdown(rows: list[dict], decision: dict, skipped: dict, now: datetime) -> str:
    d = decision
    per_question = ["| Post | Type | Open | Past the bound | " + " | ".join(_pct(f) for f in FLOORS) + " |",
                    "|---|---|---|---|" + "---|" * len(FLOORS)]
    for r in sorted(rows, key=lambda r: (not r["outside"], r["post"] or 0)):
        per_question.append(f"| {r['post']} | {r['type']} | {r['open']} | {r['outside'] or '-'} | "
                            + " | ".join(f"{r['scores'][f]:.3f}" for f in FLOORS) + " |")
    return "\n".join([
        f"## Open-bound tail floor study ({now:%Y-%m-%d %H:%M} UTC)", "",
        "Claude-era resolved numeric/discrete questions with an open bound; submitted CDF; a minimum mass beyond "
        "each open bound taken from the inside proportionally. Log score = Scoreboard numeric_score (natural log).", "",
        "Skipped: " + (", ".join(f"{k} {v}" for k, v in skipped.items() if v) or "none") + ".", "",
        *table(rows), "",
        f"Leave-one-out: mean {d['loo_mean']:+.4f} vs current {d['current']:+.4f} = **{d['loo_gain']:+.4f}/q**; "
        "picks " + ", ".join(f"{_pct(f)} {c}" for f, c in d["loo_picks"].items()) + ".", "",
        f"Pre-registered rule: build the best floor if the LOO gain > +{MIN_GAIN}/q (the mean only).", "",
        f"**Decision:** {d['verdict']} (n={d['n']}, best on all: {_pct(d['best'])}).", "",
        "### Per question", "", *per_question, "",
    ])


def main() -> None:
    from bot_helpers import silence_noisy_dependencies
    from scoreboard import all_tournament_records, latest_submitted_records, resolution_lookup, save_markdown

    silence_noisy_dependencies()
    now = datetime.now(timezone.utc)
    token = os.environ["DATA_REPO_TOKEN"]
    records = latest_submitted_records(token, all_tournament_records(token))
    rows, skipped = question_rows(records, resolution_lookup())
    decision = decide(rows)
    base = f"reviews/tail_floor_{now:%Y-%m-%d_%H%M}"
    save_markdown(f"{base}.md", markdown(rows, decision, skipped, now), token, "Tail floor study (private)")
    save_markdown(f"{base}.json", json.dumps({"rows": rows, "decision": decision, "skipped": skipped},
                                             indent=1, default=str), token, "Tail floor study details (private)")
    # Counts and the path only on the public job page.
    print(f"Tail floor study: {len(rows)} question(s) scored, {sum(1 for r in rows if r['outside'])} past an open "
          f"bound; skipped: {skipped}")
    print(f"Saved to fall26-data {base}.md and .json")


if __name__ == "__main__":
    sys.exit(main())
