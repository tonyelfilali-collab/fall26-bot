"""
Numeric + discrete width study (architect, 6 Dec; pre-registered rule; read-only, Tier A).

Data: every resolved Claude-era numeric / discrete question (Fall + MiniBench;
the latest submitted tournament log per question) with at least one logged
Claude member forecast.

Candidates, each rebuilt from the logged member forecasts with the live
combine (distributions.combine_numeric) and scored with the Scoreboard's log
score:
  A    = claude_first: pointwise median of the Claude forecasts + 5% uniform (live now)
  B    = "all": every live forecast (Claude + Flash) + 5% uniform (before 14 Nov)
  C_k  = A with spread k (1.25 / 1.5 / 2.0): the median CDF stretched around its
         median by k in the question's own x-axis (every percentile's distance from
         the median x k); mass pushed past a bound follows the bound rules (closed:
         the library's standardising rescales it inside; open: it stays in the tail);
         then the usual 5% uniform
  D_w  = A with a w = 10% / 15% uniform mix

Leave-one-out: for C and D, each question gets the k (or w) that scored best on
all the OTHER questions (ties: the milder setting). "best" = for each question,
the best of B / C / D on the others (LOO again).

Pre-registered rule: switch to the best candidate only if it beats A by more
than 0.03 per question (LOO mean) AND improves at least 55% of the questions;
otherwise keep A. Binary and MC are untouched.

The table and per-question details go to fall26-data reviews/ only; the job
log shows counts and the path only.

    poetry run python width_study.py
"""
from __future__ import annotations

import json
import os
import statistics
import sys
from datetime import datetime, timezone
from typing import Any, Callable

import numpy as np

SPREADS = (1.25, 1.5, 2.0)
UNIFORMS = (0.10, 0.15)
MIN_GAIN = 0.03
MIN_SHARE = 0.55
TYPES = ("numeric", "discrete")
EPS = 1e-9


# ---------------------------------------------------------------- the candidates (pure)


def spread_cdf(cdf: np.ndarray, k: float) -> np.ndarray:
    """The CDF stretched around its median by k on the evenly spaced grid of cdf
    locations: G(x) = F(m + (x - m) / k). Values past the grid edge keep F's edge
    value, so the mass pushed past a bound shows up as G(0) > F(0) / G(1) < F(1)."""
    values = np.maximum.accumulate(np.clip(np.asarray(cdf, dtype=float), 0.0, 1.0))
    grid = np.linspace(0.0, 1.0, len(values))
    if k == 1.0:
        return values
    # The median location: the first grid point where F reaches 0.5, interpolated.
    if values[-1] <= 0.5:
        m = 1.0
    elif values[0] >= 0.5:
        m = 0.0
    else:
        i = int(np.argmax(values >= 0.5))
        lo, hi = values[i - 1], values[i]
        m = grid[i - 1] + (grid[i] - grid[i - 1]) * ((0.5 - lo) / (hi - lo) if hi > lo else 0.0)
    source = m + (grid - m) / k
    return np.interp(source, grid, values)


def build(question: Any, distributions: list, spread: float = 1.0, weight: float = 0.05) -> Any:  # type: ignore[type-arg]
    """The live combine (pointwise median + uniform), with an optional spread of the median first."""
    from forecasting_tools.data_models.numeric_report import NumericDistribution, Percentile

    import distributions as dist

    cdfs = np.array([dist._declared_cdf(d, question) for d in distributions])
    median = spread_cdf(np.median(cdfs, axis=0), spread)
    mixed = dist.floor_cdf_steps((1 - weight) * median + weight * dist._grid(question), question)
    template = dist._template(question)
    values = [template._cdf_location_to_nominal_location(loc) for loc in dist._grid(question)]
    try:
        return NumericDistribution.from_question(
            [Percentile(value=v, percentile=float(p)) for v, p in zip(values, mixed)], question)
    except ValueError:
        return dist._to_distribution(mixed, question, template)


def variants() -> dict[str, dict]:
    out: dict[str, dict] = {"A": {"members": "claude"}, "B": {"members": "all"}}
    for k in SPREADS:
        out[f"C{k:g}"] = {"members": "claude", "spread": k}
    for w in UNIFORMS:
        out[f"D{int(round(w * 100))}"] = {"members": "claude", "weight": w}
    return out


# ---------------------------------------------------------------- leave-one-out (pure)


def loo(scores: list[dict[str, float]], family: list[str]) -> tuple[list[float], dict[str, int]]:
    """Per question, the family member with the best mean on all the other
    questions (ties: the first listed, i.e. the milder); its score on this one."""
    out, picks = [], {name: 0 for name in family}
    totals = {name: sum(s[name] for s in scores) for name in family}
    n = len(scores)
    for s in scores:
        if n < 2:
            choice = family[0]
        else:
            choice = max(family, key=lambda name: ((totals[name] - s[name]) / (n - 1), -family.index(name)))
        picks[choice] += 1
        out.append(s[choice])
    return out, picks


def compare(base: list[float], other: list[float]) -> dict[str, Any]:
    diffs = [o - b for b, o in zip(base, other)]
    n = len(diffs)
    better = sum(d > EPS for d in diffs)
    return {"n": n, "mean_diff": statistics.mean(diffs) if diffs else None, "better": better,
            "worse": sum(d < -EPS for d in diffs), "share_better": better / n if n else 0.0}


def decide(rows: list[dict]) -> dict[str, Any]:
    """The pre-registered rule on the LOO candidates B, C (k by LOO), D (w by LOO), best-of (LOO)."""
    scores = [r["scores"] for r in rows]
    a = [s["A"] for s in scores]
    c_names = [f"C{k:g}" for k in SPREADS]
    d_names = [f"D{int(round(w * 100))}" for w in UNIFORMS]
    c_loo, c_picks = loo(scores, c_names)
    d_loo, d_picks = loo(scores, d_names)
    every = ["B", *c_names, *d_names]
    best_loo, best_picks = loo(scores, every)
    candidates = {"B": [s["B"] for s in scores], "C (LOO k)": c_loo, "D (LOO w)": d_loo, "best of B/C/D (LOO)": best_loo}
    results = {name: compare(a, values) for name, values in candidates.items()}
    passing = {name: r for name, r in results.items()
               if r["n"] and r["mean_diff"] > MIN_GAIN and r["share_better"] >= MIN_SHARE}
    winner = max(passing, key=lambda name: passing[name]["mean_diff"]) if passing else None
    # The setting to build: the family's pick on ALL questions (the most-picked LOO choice).
    setting = None
    if winner == "C (LOO k)":
        setting = max(c_picks, key=c_picks.get)
    elif winner == "D (LOO w)":
        setting = max(d_picks, key=d_picks.get)
    elif winner == "best of B/C/D (LOO)":
        setting = max(best_picks, key=best_picks.get)
    elif winner == "B":
        setting = "B"
    return {"results": results, "winner": winner, "setting": setting,
            "picks": {"C": c_picks, "D": d_picks, "best": best_picks}}


# ---------------------------------------------------------------- report (pure)


def markdown(rows: list[dict], decision: dict, now: datetime, skipped: dict[str, int]) -> str:
    names = list(variants())
    lines = [f"## Numeric + discrete width study ({now:%Y-%m-%d %H:%M} UTC)", "",
             f"{len(rows)} resolved Claude-era numeric/discrete question(s) (Fall + MiniBench) with logged Claude "
             f"forecasts. Log score (natural log, higher is better). Skipped: "
             + (", ".join(f"{k} {v}" for k, v in skipped.items() if v) or "none") + ".", "",
             "### Every candidate, in-sample (mean per question; vs A: mean diff, questions better-worse)", "",
             "| Candidate | " + " | ".join(TYPES) + " | all | vs A (all) |", "|---|" + "---|" * (len(TYPES) + 2)]
    for name in names:
        cells = []
        for kind in (*TYPES, None):
            vals = [r["scores"][name] for r in rows if kind is None or r["type"] == kind]
            cells.append(f"{statistics.mean(vals):.3f} (n={len(vals)})" if vals else "-")
        c = compare([r["scores"]["A"] for r in rows], [r["scores"][name] for r in rows])
        vs = "-" if name == "A" or not c["n"] else f"{c['mean_diff']:+.3f}/q, {c['better']}-{c['worse']}"
        lines.append(f"| {name} | " + " | ".join(cells) + f" | {vs} |")
    live = [(r["submitted"], r["scores"]["A"]) for r in rows if r.get("submitted") is not None]
    if live:
        lines += ["", f"Sanity: A rebuilt minus what we submitted: {statistics.mean(a - s for s, a in live):+.3f}/q "
                      f"(n={len(live)}; differs where the live run was 'all' before claude_first, or dropped a member)."]
    lines += ["", "### Leave-one-out candidates vs A (the pre-registered test)", "",
              "| Candidate | n | Mean diff vs A per question | Better-worse | Share better | Passes (> +0.03/q and >= 55%) |",
              "|---|---|---|---|---|---|"]
    for name, r in decision["results"].items():
        ok = r["n"] and r["mean_diff"] > MIN_GAIN and r["share_better"] >= MIN_SHARE
        lines.append(f"| {name} | {r['n']} | {r['mean_diff']:+.3f} | {r['better']}-{r['worse']} | "
                     f"{r['share_better']:.0%} | {'yes' if ok else 'no'} |" if r["n"] else f"| {name} | 0 | - | - | - | no |")
    for kind in TYPES:
        sub = [r for r in rows if r["type"] == kind]
        if sub:
            d = decide(sub)
            lines.append("")
            lines.append(f"By type, {kind} (n={len(sub)}, LOO within the type): " + "; ".join(
                f"{name} {r['mean_diff']:+.3f}/q {r['better']}-{r['worse']}" for name, r in d["results"].items() if r["n"]))
    lines += ["", f"LOO picks: C {decision['picks']['C']}; D {decision['picks']['D']}; best-of {decision['picks']['best']}.", "",
              f"**Decision:** " + (f"switch to {decision['winner']} (setting {decision['setting']})" if decision["winner"]
                                   else "keep A (no candidate passes the rule)"), "",
              "### Per question", "", "| Post | Type | Claude | All | " + " | ".join(names) + " |",
              "|---|---|---|---|" + "---|" * len(names)]
    for r in sorted(rows, key=lambda r: r["post"]):
        lines.append(f"| {r['post']} | {r['type']} | {r['claude']} | {r['all']} | "
                     + " | ".join(f"{r['scores'][n]:.2f}" for n in names) + " |")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- data


def question_rows(records: list[dict], resolution_of: Callable[[Any], str | None]) -> tuple[list[dict], dict[str, int]]:
    from aggregation import is_claude_forecast, record_models_and_values
    from lab import _question_object
    from main import _saved_prediction
    from question_log import to_jsonable
    from scoreboard import forecast_score, period_of

    rows, skipped = [], {"not Claude era": 0, "unresolved": 0, "no Claude forecast": 0, "not scorable": 0}
    for record in records:
        snapshot = record.get("question") or {}
        kind = snapshot.get("question_type")
        if kind not in TYPES:
            continue
        if period_of(record.get("started_at")) != "since":
            skipped["not Claude era"] += 1
            continue
        pairs = record_models_and_values(record)
        claude = [v for m, v in pairs if is_claude_forecast(m)]
        if not claude:
            skipped["no Claude forecast"] += 1
            continue
        resolution = resolution_of(snapshot.get("id_of_post"))
        if not resolution:
            skipped["unresolved"] += 1
            continue
        try:
            question = _question_object(snapshot)

            def rebuild(values: list) -> list:  # type: ignore[type-arg]
                return [_saved_prediction(question, {"value": v, "reasoning": ""}).prediction_value for v in values]

            members = {"claude": rebuild(claude), "all": rebuild([v for _, v in pairs])}
            scores = {}
            for name, spec in variants().items():
                built = build(question, members[spec["members"]], spec.get("spread", 1.0), spec.get("weight", 0.05))
                score = forecast_score(kind, to_jsonable(built), resolution)
                if score is None:
                    raise ValueError("not scorable")
                scores[name] = score
        except Exception:
            skipped["not scorable"] += 1
            continue
        rows.append({"post": snapshot.get("id_of_post"), "type": kind, "claude": len(claude), "all": len(pairs),
                     "seasonal": bool(record.get("seasonal")), "scores": scores,
                     "submitted": forecast_score(kind, record.get("final_forecast"), resolution)})
    return rows, skipped


def main() -> None:
    from bot_helpers import silence_noisy_dependencies
    from scoreboard import all_tournament_records, latest_submitted_records, resolution_lookup, save_markdown

    silence_noisy_dependencies()
    now = datetime.now(timezone.utc)
    token = os.environ["DATA_REPO_TOKEN"]
    records = latest_submitted_records(token, all_tournament_records(token))
    rows, skipped = question_rows(records, resolution_lookup())
    decision = decide(rows) if rows else {"results": {}, "winner": None, "setting": None,
                                          "picks": {"C": {}, "D": {}, "best": {}}}
    base = f"reviews/width_study_{now:%Y-%m-%d_%H%M}"
    save_markdown(f"{base}.md", markdown(rows, decision, now, skipped), token, "Width study (private)")
    save_markdown(f"{base}.json", json.dumps({"rows": rows, "decision": decision, "skipped": skipped}, indent=1),
                  token, "Width study details (private)")
    # Counts and the path only on the public job page.
    print(f"Width study: {len(rows)} question(s) scored; skipped: {skipped}")
    print(f"Saved to fall26-data {base}.md and .json")


if __name__ == "__main__":
    sys.exit(main())
