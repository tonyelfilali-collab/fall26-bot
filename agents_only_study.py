"""
Agents-only study (architect, 13 Dec; pre-registered rule; read-only, Tier A).

"agents_only" = the live combine (aggregation.combine_saved: binary median +
final steps, MC per-option median + floor, numeric pointwise median + 5%
uniform) of agent1 + agent2 only; when no agent answered, Fable + plain Opus
(the Claude-only combine), i.e. the same as claude_first there.

Part 1, every Fall question resolved since SINCE (6 Dec): id, type, era (before
/ after 21 Oct 18:41 UTC), our peer score, and the log score of submitted,
agent1, agent2, Fable, plain Opus, claude_first and agents_only; totals by era
(fall_diagnosis.build_rows, plus the agents_only column).

Part 2, every Claude-era resolved question (Fall + MiniBench; the latest
submitted log per question): agents_only vs claude_first (both rebuilt from the
logged forecasts with the same combine): n, mean log score per question, by
type, and win share.

Pre-registered rule (written before the numbers were seen): build agents-only
only if, on the Claude-era questions where at least one agent answered (the only
ones where the two can differ), agents_only beats claude_first by more than
0.03 per question AND is better on at least 52% of them (ties count as not
better), with n >= 60. The same test on ALL Claude-era questions is shown too;
if it passes on the agent subset only, report instead of building.

The tables go to fall26-data reviews/ only; the job log shows counts and the
path only.

    poetry run python agents_only_study.py
"""
from __future__ import annotations

import json
import os
import statistics
import sys
from datetime import datetime, timezone
from typing import Any, Callable

import fall_diagnosis as fd

SINCE = "2026-12-06"
AGENTS = (fd.MEMBERS["agent1"], fd.MEMBERS["agent2"])
MIN_GAIN = 0.03
MIN_SHARE = 0.52
MIN_N = 60
TYPES = fd.TYPES
EPS = 1e-9
COLUMNS = ("submitted", "agent1", "agent2", "fable", "opus", "claude_first", "agents_only")


def _is_agent(model: str | None) -> bool:
    return str(model or "").removeprefix("replay/") in AGENTS


def split(record: dict) -> tuple[list, list]:  # type: ignore[type-arg]
    """(every Claude forecast, the agent forecasts) in a log, in log order."""
    from aggregation import is_claude_forecast, record_models_and_values

    pairs = record_models_and_values(record)
    return [v for m, v in pairs if is_claude_forecast(m)], [v for m, v in pairs if _is_agent(m)]


def agents_only_value(snapshot: dict, record: dict, combine: Callable[[dict, list], Any]) -> Any:  # type: ignore[type-arg]
    """The agents-only forecast: the agents' combine, else the Claude-only combine, else None."""
    claude, agents = split(record)
    if agents:
        return combine(snapshot, agents)
    return combine(snapshot, claude) if claude else None


# ---------------------------------------------------------------- part 1: Fall since SINCE


def fall_rows(posts: list[dict], records_by_post: dict[int, list[dict]],
              combine: Callable[[dict, list], Any] | None = None) -> list[dict]:  # type: ignore[type-arg]
    from aggregation import combine_saved
    from resolved_review import when
    from scoreboard import forecast_score

    combine = combine or combine_saved
    recent = [p for p in posts if str((p.get("question") or {}).get("actual_resolve_time")
                                      or (p.get("question") or {}).get("resolution_set_time") or "")[:10] >= SINCE]
    rows = fd.build_rows(recent, records_by_post, combine=combine)
    by_post = {p["id"]: p for p in recent}
    for row in rows:
        question = by_post[row["post"]]["question"]
        scoring_time = when(question.get("spot_scoring_time") or question.get("cp_reveal_time")
                            or question.get("actual_close_time") or question.get("scheduled_close_time"))
        record = fd.choose_log(records_by_post.get(row["post"], []), scoring_time)
        row["agents"] = len(split(record)[1]) if record else 0
        if record and row["resolution"] is not None:
            try:
                value = agents_only_value(record.get("question") or {}, record, combine)
                row["scores"]["agents_only"] = None if value is None else forecast_score(row["type"], value, row["resolution"])
            except Exception:
                row["scores"]["agents_only"] = None
    return rows


def fall_totals(rows: list[dict]) -> list[str]:
    lines = ["| Era | Questions | Peer sum | Peer mean | " + " | ".join(f"{c} (mean log)" for c in COLUMNS) + " |",
             "|---|---|---|---|" + "---|" * len(COLUMNS)]
    for name, group in (("before (Flash era)", [r for r in rows if r["era"] == "before"]),
                        ("after (Claude era)", [r for r in rows if r["era"] == "after"]), ("all", rows)):
        peers = [r["peer"] for r in group if r["peer"] is not None]
        cells = []
        for c in COLUMNS:
            vals = [r["scores"][c] for r in group if r["scores"].get(c) is not None]
            cells.append(f"{statistics.mean(vals):+.3f} (n={len(vals)})" if vals else "-")
        peer_text = f"{sum(peers):+.1f} | {sum(peers) / len(peers):+.1f}" if peers else "- | -"
        lines.append(f"| {name} | {len(group)} | {peer_text} | " + " | ".join(cells) + " |")
    lines += ["", "Columns on the same row cover different questions where a member did not answer (see n)."]
    return lines


def fall_table(rows: list[dict]) -> list[str]:
    lines = ["| Post | Type | Era | Resolved | Agents | Peer | " + " | ".join(COLUMNS) + " |",
             "|---|---|---|---|---|---|" + "---|" * len(COLUMNS)]
    for r in sorted(rows, key=lambda r: r["post"]):
        peer = "-" if r["peer"] is None else f"{r['peer']:.1f}"
        cells = ["-" if r["scores"].get(c) is None else f"{r['scores'][c]:.2f}" for c in COLUMNS]
        lines.append(f"| [{r['post']}](https://www.metaculus.com/questions/{r['post']}) | {r['type']} | {r['era']} | "
                     f"{r['resolved_at'][:10]} | {r.get('agents', 0)} | {peer} | " + " | ".join(cells) + " |")
    return lines


# ---------------------------------------------------------------- part 2: every Claude-era question


def claude_era_rows(records: list[dict], resolution_of: Callable[[Any], str | None],
                    combine: Callable[[dict, list], Any] | None = None) -> tuple[list[dict], dict[str, int]]:  # type: ignore[type-arg]
    from aggregation import combine_saved
    from scoreboard import forecast_score, period_of

    combine = combine or combine_saved
    rows, skipped = [], {"not Claude era": 0, "no Claude forecast": 0, "unresolved": 0, "not scorable": 0}
    for record in records:
        snapshot = record.get("question") or {}
        kind = snapshot.get("question_type")
        if kind not in TYPES:
            continue
        if period_of(record.get("started_at")) != "since":
            skipped["not Claude era"] += 1
            continue
        claude, agents = split(record)
        if not claude:
            skipped["no Claude forecast"] += 1
            continue
        resolution = resolution_of(snapshot.get("id_of_post"))
        if not resolution or str(resolution).lower() in ("annulled", "ambiguous"):
            skipped["unresolved"] += 1
            continue
        if kind == "binary":
            resolution = str(resolution).lower()
        try:
            first = forecast_score(kind, combine(snapshot, claude), resolution)
            only = forecast_score(kind, agents_only_value(snapshot, record, combine), resolution)
            if first is None or only is None:
                raise ValueError("not scorable")
        except Exception:
            skipped["not scorable"] += 1
            continue
        rows.append({"post": snapshot.get("id_of_post"), "type": kind, "seasonal": bool(record.get("seasonal")),
                     "agents": len(agents), "claude": len(claude), "claude_first": first, "agents_only": only,
                     "submitted": forecast_score(kind, record.get("final_forecast"), resolution)})
    return rows, skipped


def compare(rows: list[dict]) -> dict[str, Any]:
    diffs = [r["agents_only"] - r["claude_first"] for r in rows]
    n = len(diffs)
    better = sum(d > EPS for d in diffs)
    return {"n": n, "agents_only_mean": statistics.mean(r["agents_only"] for r in rows) if n else None,
            "claude_first_mean": statistics.mean(r["claude_first"] for r in rows) if n else None,
            "mean_diff": statistics.mean(diffs) if n else None, "better": better,
            "worse": sum(d < -EPS for d in diffs), "ties": sum(abs(d) <= EPS for d in diffs),
            "share_better": better / n if n else 0.0}


def passes(stats: dict[str, Any]) -> bool:
    return bool(stats["n"] >= MIN_N and stats["mean_diff"] is not None and stats["mean_diff"] > MIN_GAIN
                and stats["share_better"] >= MIN_SHARE)


def decide(rows: list[dict]) -> dict[str, Any]:
    with_agent = [r for r in rows if r["agents"]]
    primary, every = compare(with_agent), compare(rows)
    if passes(primary) and passes(every):
        verdict = "build"
    elif passes(primary):
        verdict = "report (passes on the agent subset only)"
    else:
        verdict = "keep claude_first"
    return {"primary": primary, "all": every, "verdict": verdict}


def compare_table(rows: list[dict]) -> list[str]:
    lines = ["| Group | n | agents_only mean | claude_first mean | Diff per question | Better-worse-tie | Win share | Passes |",
             "|---|---|---|---|---|---|---|---|"]
    with_agent = [r for r in rows if r["agents"]]
    groups = [("Claude era, an agent answered (the test)", with_agent), ("all Claude era", rows)]
    groups += [(f"  {kind} (agent answered)", [r for r in with_agent if r["type"] == kind]) for kind in TYPES]
    groups += [("  seasonal (agent answered)", [r for r in with_agent if r["seasonal"]]),
               ("  MiniBench (agent answered)", [r for r in with_agent if not r["seasonal"]]),
               ("  both agents answered", [r for r in with_agent if r["agents"] >= 2])]
    for name, group in groups:
        s = compare(group)
        if not s["n"]:
            lines.append(f"| {name} | 0 | - | - | - | - | - | - |")
            continue
        lines.append(f"| {name} | {s['n']} | {s['agents_only_mean']:+.3f} | {s['claude_first_mean']:+.3f} | "
                     f"{s['mean_diff']:+.3f} | {s['better']}-{s['worse']}-{s['ties']} | {s['share_better']:.0%} | "
                     f"{'yes' if passes(s) else 'no'} |")
    return lines


# ---------------------------------------------------------------- report


def markdown(fall: list[dict], rows: list[dict], decision: dict, skipped: dict[str, int], now: datetime) -> str:
    p = decision["primary"]
    return "\n".join([
        f"## Agents-only study ({now:%Y-%m-%d %H:%M} UTC)", "",
        "agents_only = live combine of agent1 + agent2 (Fable + plain Opus only when no agent answered). "
        "Log score: Scoreboard formulas (natural log; higher is better).", "",
        f"### Part 1: Fall questions resolved since {SINCE} ({len(fall)})", "", *fall_totals(fall), "", *fall_table(fall), "",
        "### Part 2: agents_only vs claude_first, every Claude-era resolved question (Fall + MiniBench)", "",
        "Skipped: " + (", ".join(f"{k} {v}" for k, v in skipped.items() if v) or "none") + ".", "",
        *compare_table(rows), "",
        f"Pre-registered rule: agent subset, diff > +{MIN_GAIN}/q AND win share >= {MIN_SHARE:.0%} AND n >= {MIN_N}; "
        "ties count as not better; must also pass on all Claude-era questions to build.", "",
        f"**Decision:** {decision['verdict']} (test: n={p['n']}, "
        + (f"{p['mean_diff']:+.3f}/q, win share {p['share_better']:.0%})" if p["n"] else "no data)"), "",
    ])


def main() -> None:
    from bot_helpers import silence_noisy_dependencies
    from resolved_review import resolved_posts
    from scoreboard import all_tournament_records, latest_submitted_records, resolution_lookup, save_markdown

    silence_noisy_dependencies()
    now = datetime.now(timezone.utc)
    token = os.environ["DATA_REPO_TOKEN"]
    records = all_tournament_records(token)
    records_by_post: dict[int, list[dict]] = {}
    for record in records:
        try:
            records_by_post.setdefault(int((record.get("question") or {}).get("id_of_post")), []).append(record)
        except (TypeError, ValueError):
            continue
    fall = fall_rows(resolved_posts(), records_by_post)
    rows, skipped = claude_era_rows(latest_submitted_records(token, records), resolution_lookup())
    decision = decide(rows)
    base = f"reviews/agents_only_{now:%Y-%m-%d_%H%M}"
    save_markdown(f"{base}.md", markdown(fall, rows, decision, skipped, now), token, "Agents-only study (private)")
    save_markdown(f"{base}.json", json.dumps({"fall": fall, "rows": rows, "decision": decision, "skipped": skipped},
                                             indent=1, default=str), token, "Agents-only study details (private)")
    # Counts and the path only on the public job page.
    print(f"Agents-only study: Fall since {SINCE}: {len(fall)} row(s); Claude era: {len(rows)} question(s) scored, "
          f"{sum(1 for r in rows if r['agents'])} with an agent; skipped: {skipped}")
    print(f"Saved to fall26-data {base}.md and .json")


if __name__ == "__main__":
    sys.exit(main())
