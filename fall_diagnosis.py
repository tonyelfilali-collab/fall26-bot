"""
Fall diagnosis (architect, 6 Dec; read-only, Tier A): why we fell from rank 83
(28 Nov) to 116 when a large batch resolved.

One row per resolved Fall question (33121): id, type, when we forecast it and
the era (before / after FRONTIER_SWITCH_ON, 21 Oct 18:41 UTC), whether it
resolved since 28 Nov, the lineup used (aggregation + the models that
answered), our Metaculus peer score, and the log score (scoreboard formulas) of
the submitted forecast next to agent1 alone, agent2 alone, plain Opus, Fable
and the claude_first median (the live combine of the Claude forecasts only,
aggregation.combine_saved).

Then: totals by era (and for the batch resolved since 28 Nov); agent1 alone vs
submitted (mean difference per question, by type, and how many questions each
wins); every Claude member vs submitted; the 10 biggest losses (lowest peer
score) with a short hint at the cause.

Data: resolved posts with our own forecasts and score data (METACULUS_TOKEN,
resolved_review.resolved_posts) and the latest submitted question log before
the scoring time (fall26-data). Forecasts nothing, spends nothing. The report
goes to fall26-data reviews/ only; the job log shows counts and the path only.

    poetry run python fall_diagnosis.py
"""
from __future__ import annotations

import json
import os
import statistics
import sys
from datetime import datetime, timezone
from typing import Any, Callable

BATCH_SINCE = "2026-11-28"
MEMBERS = {
    "agent1": "anthropic/claude-opus-5-5-agent",
    "agent2": "anthropic/claude-opus-5-5-agent2",
    "opus": "anthropic/claude-opus-5-5",
    "fable": "anthropic/claude-fable-5-2",
}
COLUMNS = ("submitted", *MEMBERS, "claude_first")
TYPES = ("binary", "multiple_choice", "numeric", "discrete")


def _short(model: str | None) -> str:
    return str(model or "?").removeprefix("replay/").split("/")[-1]


def resolution_text(question: dict) -> str | None:
    resolution = question.get("resolution")
    if resolution is None or str(resolution).lower() in ("annulled", "ambiguous"):
        return None
    return str(resolution).lower() if question.get("type") == "binary" else str(resolution)


def choose_log(logs: list[dict], scoring_time: datetime | None) -> dict | None:
    """The latest submitted log started before the scoring time (else the latest submitted)."""
    from resolved_review import when

    submitted = [r for r in logs if r.get("submitted")]
    before = [r for r in submitted if scoring_time is None or (when(r.get("started_at")) or scoring_time) <= scoring_time]
    return max(before or submitted, key=lambda r: r.get("started_at", ""), default=None)


def member_values(record: dict) -> dict[str, Any]:
    """The last live forecast of each Claude member in the log."""
    from aggregation import record_models_and_values

    out: dict[str, Any] = {}
    for model, value in record_models_and_values(record):
        name = str(model or "").removeprefix("replay/")
        for key, wanted in MEMBERS.items():
            if name == wanted:
                out[key] = value
    return out


def lineup(record: dict | None) -> str:
    if not record:
        return "no log"
    from aggregation import record_models_and_values

    used = (record.get("aggregation") or {}).get("used") or "all"
    models = [_short(m) for m, _ in record_models_and_values(record)]
    return f"{used}: " + (", ".join(models) or "none")


def outcome_hint(kind: str, forecast: Any, resolution: str) -> str:
    """Where the outcome fell on our submitted forecast (private report only)."""
    try:
        if kind == "binary":
            p = float(forecast)
            return f"we gave {p if resolution == 'yes' else 1 - p:.0%} to what happened ({resolution})"
        if kind == "multiple_choice":
            options = {o["option_name"]: o["probability"] for o in forecast.get("predicted_options", [])}
            top = max(options, key=options.get)
            return f"we gave {options.get(resolution, 0):.0%} to the winner; our top option {top!r} {options[top]:.0%}"
        points = forecast.get("declared_percentiles") or []
        if resolution in ("below_lower_bound", "above_upper_bound"):
            edge = points[0]["percentile"] if resolution == "below_lower_bound" else 1 - points[-1]["percentile"]
            return f"outcome {resolution.replace('_', ' ')}; our mass there {edge:.1%}"
        x = float(resolution)
        below = next((p["percentile"] for p in reversed(points) if p["value"] <= x), 0.0)
        return f"outcome {x:g} at our CDF {below:.0%}"
    except Exception:
        return "-"


def build_rows(posts: list[dict], records_by_post: dict[int, list[dict]],
               combine: Callable[[dict, list], Any] | None = None) -> list[dict]:  # type: ignore[type-arg]
    from aggregation import combine_saved, is_claude_forecast, record_models_and_values
    from resolved_review import peer_score, scored_entry, when
    from scoreboard import forecast_score, period_of

    combine = combine or combine_saved
    rows = []
    for post in posts:
        question = post.get("question")
        if not question or question.get("type") not in TYPES:
            continue
        kind = question["type"]
        mine = question.get("my_forecasts") or {}
        scoring_time = when(question.get("spot_scoring_time") or question.get("cp_reveal_time")
                            or question.get("actual_close_time") or question.get("scheduled_close_time"))
        resolved_at = str(question.get("actual_resolve_time") or question.get("resolution_set_time") or "")
        record = choose_log(records_by_post.get(post["id"], []), scoring_time)
        resolution = resolution_text(question)
        row: dict[str, Any] = {
            "post": post["id"], "type": kind, "title": (post.get("title") or "")[:90],
            "resolved_at": resolved_at[:16], "batch": resolved_at[:10] >= BATCH_SINCE,
            "forecast_at": (record or {}).get("started_at"),
            "era": ("after" if period_of(record.get("started_at")) == "since" else "before") if record else
                   ("after" if str(question.get("open_time") or "")[:16] >= "2026-10-21T18:41" else "before"),
            "lineup": lineup(record), "peer": peer_score(mine.get("score_data")),
            "on_metaculus": bool(scored_entry(mine.get("history") or [], scoring_time)),
            "resolution": resolution, "scores": {}, "hint": "-",
        }
        if record and resolution is not None:
            snapshot = record.get("question") or {}
            row["scores"]["submitted"] = forecast_score(kind, record.get("final_forecast"), resolution)
            values = member_values(record)
            for key, value in values.items():
                try:
                    row["scores"][key] = forecast_score(kind, value, resolution)
                except (TypeError, ValueError):
                    pass
            claude = [v for m, v in record_models_and_values(record) if is_claude_forecast(m)]
            if claude:
                try:
                    row["scores"]["claude_first"] = forecast_score(kind, combine(snapshot, claude), resolution)
                except Exception:
                    row["scores"]["claude_first"] = None
            row["hint"] = outcome_hint(kind, record.get("final_forecast"), resolution)
        rows.append(row)
    return sorted(rows, key=lambda r: (r["peer"] is None, r["peer"] if r["peer"] is not None else 0))


def _mean(values: list[float]) -> str:
    return f"{statistics.mean(values):+.3f}" if values else "-"


def _sum_peer(rows: list[dict]) -> tuple[int, float]:
    peers = [r["peer"] for r in rows if r["peer"] is not None]
    return len(peers), sum(peers)


def era_table(rows: list[dict]) -> list[str]:
    lines = ["| Group | Questions | With peer | Peer sum | Peer mean | Submitted log score mean |", "|---|---|---|---|---|---|"]
    groups = [("before (Flash era)", [r for r in rows if r["era"] == "before"]),
              ("after (Claude era)", [r for r in rows if r["era"] == "after"]),
              (f"resolved since {BATCH_SINCE}", [r for r in rows if r["batch"]]),
              (f"  of which Claude era", [r for r in rows if r["batch"] and r["era"] == "after"]),
              ("all", rows)]
    for name, group in groups:
        n, total = _sum_peer(group)
        logs = [r["scores"]["submitted"] for r in group if r["scores"].get("submitted") is not None]
        lines.append(f"| {name} | {len(group)} | {n} | {total:+.1f} | {total / n:+.1f} | {_mean(logs)} |" if n else
                     f"| {name} | {len(group)} | 0 | - | - | {_mean(logs)} |")
    lines += ["", "| Era | " + " | ".join(TYPES) + " |", "|---|" + "---|" * len(TYPES)]
    for era in ("before", "after"):
        cells = []
        for kind in TYPES:
            n, total = _sum_peer([r for r in rows if r["era"] == era and r["type"] == kind])
            cells.append(f"{total / n:+.1f} mean, {total:+.0f} sum (n={n})" if n else "-")
        lines.append(f"| {era} | " + " | ".join(cells) + " |")
    return lines


def member_vs_submitted(rows: list[dict], member: str) -> dict[str, Any]:
    """Mean (member - submitted) log score per question, by type, and wins."""
    out: dict[str, Any] = {}
    for kind in (*TYPES, "all"):
        pairs = [(r["scores"][member], r["scores"]["submitted"]) for r in rows
                 if (kind == "all" or r["type"] == kind) and r["scores"].get(member) is not None
                 and r["scores"].get("submitted") is not None]
        diffs = [m - s for m, s in pairs]
        out[kind] = {"n": len(diffs), "mean_diff": statistics.mean(diffs) if diffs else None,
                     "member_wins": sum(d > 1e-9 for d in diffs), "submitted_wins": sum(d < -1e-9 for d in diffs),
                     "ties": sum(abs(d) <= 1e-9 for d in diffs),
                     "member_mean": statistics.mean(m for m, _ in pairs) if pairs else None,
                     "submitted_mean": statistics.mean(s for _, s in pairs) if pairs else None}
    return out


def member_table(rows: list[dict]) -> list[str]:
    claude_era = [r for r in rows if r["era"] == "after"]
    lines = ["| Forecast vs submitted (Claude era) | " + " | ".join(TYPES) + " | all |", "|---|" + "---|" * (len(TYPES) + 1)]
    for member in (*MEMBERS, "claude_first"):
        stats = member_vs_submitted(claude_era, member)
        cells = []
        for kind in (*TYPES, "all"):
            s = stats[kind]
            cells.append("-" if not s["n"] else
                         f"{s['mean_diff']:+.3f}/q (n={s['n']}; wins {s['member_wins']}-{s['submitted_wins']}"
                         + (f", {s['ties']} tie" if s["ties"] else "") + ")")
        lines.append(f"| {member} | " + " | ".join(cells) + " |")
    lines += ["", "Difference = member log score minus submitted log score, mean per question where the member "
              "forecast (positive = the member alone would have scored better). Wins = member better - submitted better."]
    return lines


def row_table(rows: list[dict]) -> list[str]:
    lines = ["| Post | Type | Forecast at | Era | Batch | Lineup | Peer | " + " | ".join(COLUMNS) + " |",
             "|---|---|---|---|---|---|---|" + "---|" * len(COLUMNS)]
    for r in sorted(rows, key=lambda r: r["post"]):
        peer = "-" if r["peer"] is None else f"{r['peer']:.1f}"
        cells = ["-" if r["scores"].get(c) is None else f"{r['scores'][c]:.2f}" for c in COLUMNS]
        lines.append(f"| [{r['post']}](https://www.metaculus.com/questions/{r['post']}) | {r['type']} | "
                     f"{str(r['forecast_at'] or '-')[:16]} | {r['era']} | {'yes' if r['batch'] else ''} | {r['lineup']} | "
                     f"{peer} | " + " | ".join(cells) + " |")
    return lines


def losses(rows: list[dict], count: int = 10) -> list[str]:
    worst = [r for r in rows if r["peer"] is not None][:count]
    lines = ["| Post | Type | Era | Peer | Lineup | Submitted | Best Claude member | Where the outcome fell |", "|---|---|---|---|---|---|---|---|"]
    for r in worst:
        members = {k: v for k, v in r["scores"].items() if k in MEMBERS and v is not None}
        best = max(members, key=members.get) if members else None
        best_text = f"{best} {members[best]:.2f}" if best else "-"
        sub = r["scores"].get("submitted")
        lines.append(f"| [{r['post']}](https://www.metaculus.com/questions/{r['post']}) {r['title'][:50]} | {r['type']} | "
                     f"{r['era']} | {r['peer']:.1f} | {r['lineup']} | {'-' if sub is None else f'{sub:.2f}'} | {best_text} | {r['hint']} |")
    return lines


def markdown(rows: list[dict], now: datetime) -> str:
    return "\n".join([
        f"## Fall diagnosis ({now:%Y-%m-%d %H:%M} UTC)", "",
        f"{len(rows)} resolved Fall question(s); era cut 21 Oct 18:41 UTC (our forecast time, else open time); "
        f"batch = resolved since {BATCH_SINCE}. Peer = our Metaculus peer score (spot). Log scores: scoreboard formulas "
        "(natural log; higher is better).", "",
        "### Totals by era", "", *era_table(rows), "",
        "### Claude members alone vs submitted", "", *member_table(rows), "",
        "### 10 biggest losses (lowest peer score)", "", *losses(rows), "",
        "### Every question", "", *row_table(rows), "",
    ])


def main() -> None:
    from bot_helpers import silence_noisy_dependencies
    from resolved_review import resolved_posts
    from scoreboard import all_tournament_records, save_markdown

    silence_noisy_dependencies()
    now = datetime.now(timezone.utc)
    token = os.environ["DATA_REPO_TOKEN"]
    posts = resolved_posts()
    records_by_post: dict[int, list[dict]] = {}
    for record in all_tournament_records(token):
        try:
            records_by_post.setdefault(int((record.get("question") or {}).get("id_of_post")), []).append(record)
        except (TypeError, ValueError):
            continue
    rows = build_rows(posts, records_by_post)
    base = f"reviews/diagnosis_{now:%Y-%m-%d_%H%M}"
    save_markdown(f"{base}.md", markdown(rows, now), token, "Fall diagnosis (private)")
    save_markdown(f"{base}.json", json.dumps(rows, indent=1, default=str), token, "Fall diagnosis details (private)")
    # Counts and the path only: never scores, forecasts or outcomes on the public job page.
    print(f"Resolved posts: {len(posts)}; rows: {len(rows)}; with a peer score: {sum(r['peer'] is not None for r in rows)}; "
          f"with a submitted log score: {sum(r['scores'].get('submitted') is not None for r in rows)}")
    print(f"Saved to fall26-data {base}.md and .json")


if __name__ == "__main__":
    sys.exit(main())
