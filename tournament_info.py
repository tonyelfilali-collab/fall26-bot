"""
Read-only facts about our target tournaments, for the "Tournament info"
workflow: each tournament's id, slug and dates, and the open/close times of
its currently open questions. Forecasts nothing, spends nothing.
--audit: every question of each tournament (any state), its open/close
times, and whether our bot forecast it: to rule out a silent miss. Plus a RAW
count (architect, 4 Oct) that doesn't use the library: /api/posts/ called
directly, no status or type filter, every page, every post type (a type the
library can't read would show up here and not in the audit). And newer
MiniBench rounds (the next tournament ids). Ids, types, states and times
only, never forecasts.
--standing: our bot's Metaculus username, and its rank, score and 95% range on
each tournament's leaderboard (public on Metaculus; no forecasts).
EXTRA_TOURNAMENTS (slugs or ids, comma-separated): another tournament's facts
(name, id, dates, prize pool, leaderboard size) and its RAW post count by kind.
CHECK_COMMENT (a post id): yes/no only: our private comment exists, and its
"Final Prediction" equals the forecast we submitted (binary). No values shown.

    poetry run python tournament_info.py [--audit] [--standing]
"""
from __future__ import annotations

import asyncio
import os
import re
import sys
from datetime import datetime, timezone

import requests

from bot_helpers import silence_noisy_dependencies

silence_noisy_dependencies()

from forecasting_tools import ApiFilter, MetaculusClient  # noqa: E402

import bot_config  # noqa: E402
from minibench import current_minibench  # noqa: E402

API = "https://www.metaculus.com/api"
MAX_QUESTIONS_SHOWN = 10


def tournament_facts(slug_or_id: str | int) -> list[str]:
    response = requests.get(
        f"{API}/projects/tournaments/{slug_or_id}/",
        headers={"Authorization": f"Token {os.environ['METACULUS_TOKEN']}"},
        timeout=30,
    )
    if response.status_code != 200:
        return [f"- Tournament lookup: HTTP {response.status_code}"]
    data = response.json()
    return [
        f"- Name: {data.get('name')}",
        f"- Id: {data.get('id')}, slug: `{data.get('slug')}`",
        f"- Start: {data.get('start_date')}, close: {data.get('close_date')}",
    ] + ([f"- Prize pool: {data.get('prize_pool')}"] if data.get("prize_pool") else [])


def leaderboard_size_line(slug_or_id: str | int, get=requests.get) -> str:  # type: ignore[no-untyped-def]
    """How many entries (bots and people) the tournament's leaderboard lists."""
    tid = slug_or_id
    if not str(tid).isdigit():
        found = get(f"{API}/projects/tournaments/{tid}/", headers=_auth(), timeout=30)
        tid = found.json().get("id", tid) if found.status_code == 200 else tid
    response = get(f"{API}/leaderboards/project/{tid}/", headers=_auth(), timeout=60)
    if response.status_code != 200:
        return f"- Leaderboard: not readable (HTTP {response.status_code})"
    sizes = [f"{name.removeprefix(', ') or 'leaderboard'} {len(b.get('entries') or [])}"
             for name, b in leaderboards(response.json())]
    return f"- Leaderboard entries: {', '.join(sizes) or 'none'}"


FINAL_PREDICTION = re.compile(r"\*Final Prediction\*:\s*([0-9.]+)%")


def comment_check_lines(post_id: str | int, get=requests.get) -> list[str]:  # type: ignore[no-untyped-def]
    """Yes/no only (the job page is public): does our private comment exist on
    the post, and does its "Final Prediction" equal our latest submitted
    forecast? Never prints the comment or the forecast."""
    response = get(f"{API}/users/me/", headers=_auth(), timeout=30)
    if response.status_code != 200:
        return [f"- Our account: not readable (HTTP {response.status_code})"]
    me = response.json().get("id")
    response = get(f"{API}/posts/{post_id}/", headers=_auth(), timeout=30)
    if response.status_code != 200:
        return [f"- Post {post_id}: not readable (HTTP {response.status_code})"]
    question = response.json().get("question") or {}
    latest = (question.get("my_forecasts") or {}).get("latest") or {}
    values = latest.get("forecast_values")
    lines = [f"- Post {post_id} ({question.get('type')}): our forecast on Metaculus: {'yes' if values else 'no'}"]
    # The comments API's filters aren't documented: try a few, counts only.
    comments: list = []
    for params in ({"post": post_id, "author": me}, {"post": post_id, "is_private": "true"},
                   {"on_post": post_id, "author": me}, {"author": me}):
        response = get(f"{API}/comments/", params={**params, "limit": 100}, headers=_auth(), timeout=30)
        data = response.json() if response.status_code == 200 else {}
        found = data.get("results", []) if isinstance(data, dict) else data
        lines.append(f"- Comments query {'+'.join(params)}: HTTP {response.status_code}, {len(found)} returned")
        comments += [c for c in found if isinstance(c, dict) and c not in comments]
    def author(c: dict):  # type: ignore[no-untyped-def]
        a = c.get("author")
        return a.get("id") if isinstance(a, dict) else a

    # The filter is checked here too, in case the API ignores a parameter.
    ours = [c for c in comments if isinstance(c, dict) and author(c) == me and c.get("on_post", int(post_id)) == int(post_id)]
    lines.append(f"- Our comment exists: {'yes' if ours else 'no'} ({len(ours)} found)")
    if not ours:
        return lines
    newest = max(ours, key=lambda c: c.get("created_at") or "")
    lines.append(f"- Newest one is private: {'yes' if newest.get('is_private') else 'no'}")
    found = FINAL_PREDICTION.findall(newest.get("text") or "")
    if question.get("type") != "binary" or not values:
        return lines + ["- Final Prediction = submitted forecast: not checked (binary questions only)"]
    same = bool(found) and abs(float(found[-1]) / 100 - float(values[-1])) < 0.0005
    return lines + [f"- Final Prediction = submitted forecast: {'yes' if same else 'no'}"
                    + ("" if found else " (no Final Prediction line)")]


def open_question_lines(slug_or_id: str | int) -> list[str]:
    questions = MetaculusClient().get_all_open_questions_from_tournament(slug_or_id)
    lines = [
        f"- Open questions right now: {len(questions)}",
        "",
        "| Question | Type | Opens (UTC) | Closes (UTC) | Open for (hours) |",
        "|---|---|---|---|---|",
    ]
    for q in sorted(questions, key=lambda q: q.close_time or q.open_time)[
        :MAX_QUESTIONS_SHOWN
    ]:
        hours = (
            f"{(q.close_time - q.open_time).total_seconds() / 3600:.1f}"
            if q.open_time and q.close_time
            else "?"
        )
        lines.append(
            f"| [{q.id_of_post}]({q.page_url}) | {q.question_type} "
            f"| {q.open_time:%Y-%m-%d %H:%M} | {q.close_time:%Y-%m-%d %H:%M} | {hours} |"
            if q.open_time and q.close_time
            else f"| [{q.id_of_post}]({q.page_url}) | {q.question_type} | ? | ? | ? |"
        )
    return lines


def audit_lines(slug_or_id: str | int) -> list[str]:
    """Every question (open, closed, resolved, upcoming), and whether we forecast it."""
    api_filter = ApiFilter(
        allowed_tournaments=[slug_or_id],
        allowed_statuses=["upcoming", "open", "closed", "resolved"],
        allowed_types=["binary", "numeric", "discrete", "multiple_choice"],
        group_question_mode="unpack_subquestions",
    )
    questions = asyncio.run(MetaculusClient().get_questions_matching_filter(api_filter))
    now = datetime.now(timezone.utc)
    missed = [
        q for q in questions
        if not q.already_forecasted and q.close_time is not None and q.close_time <= now
        and q.open_time is not None and q.open_time <= now
    ]
    lines = [
        f"- Questions in any state: {len(questions)}; forecast by us: "
        f"{sum(bool(q.already_forecasted) for q in questions)}; closed without our forecast: {len(missed)}",
        "",
        "| Question | Type | State | Opens (UTC) | Closes (UTC) | Forecast by us |",
        "|---|---|---|---|---|---|",
    ]
    def when(t):  # type: ignore[no-untyped-def]
        return f"{t:%Y-%m-%d %H:%M}" if t else "?"

    for q in sorted(questions, key=lambda q: (q.open_time or now, q.id_of_post)):
        state = getattr(q.state, "value", q.state)
        lines.append(
            f"| [{q.id_of_post}]({q.page_url}) | {q.question_type} | {state} | {when(q.open_time)} "
            f"| {when(q.close_time)} | {'yes' if q.already_forecasted else '**no**'} |"
        )
    return lines


def _auth() -> dict:
    return {"Authorization": f"Token {os.environ['METACULUS_TOKEN']}"}


def raw_posts(tournament: str | int, get=requests.get) -> list[dict]:  # type: ignore[no-untyped-def]
    """Every post of a tournament, straight from /api/posts/ (no status or
    type filter, all pages), reduced to id / type / state / times / whether we
    forecast it. Independent of the library's parsing and filters."""
    rows, offset = [], 0
    while True:
        # with_cp only adds data (our forecasts, the community prediction); it filters nothing.
        response = get(f"{API}/posts/", params={"tournaments": tournament, "limit": 100, "offset": offset, "with_cp": "true"},
                       headers=_auth(), timeout=30)
        response.raise_for_status()
        data = response.json()
        results = data.get("results", [])
        for post in results:
            rows.append(raw_row(post))
        if not data.get("next") or not results:
            return rows
        offset += len(results)


def raw_row(post: dict) -> dict:
    """One post: its kind (question type, group, conditional, notebook, ...)."""
    question = post.get("question") or {}
    if question:
        kind = question.get("type") or "question (no type)"
    elif post.get("group_of_questions") is not None:
        kind = "group_of_questions"
    elif post.get("conditional") is not None:
        kind = "conditional"
    elif post.get("notebook") is not None:
        kind = "notebook"
    else:
        kind = "unknown"
    mine = question.get("my_forecasts")
    return {
        "id": post.get("id"),
        "kind": kind,
        "state": post.get("status") or question.get("status"),
        "opens": question.get("open_time") or post.get("open_time"),
        "closes": question.get("scheduled_close_time") or post.get("scheduled_close_time"),
        # None: the API didn't say (no my_forecasts field), not "no".
        "ours": bool(mine.get("latest")) if isinstance(mine, dict) else None,
    }


def raw_lines(tournament: str | int) -> list[str]:
    rows = sorted(raw_posts(tournament), key=lambda r: (r["opens"] or "", r["id"] or 0))
    kinds: dict[str, int] = {}
    for r in rows:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    lines = [
        f"- RAW /api/posts/ (no status or type filter, all pages): {len(rows)} post(s); by kind: "
        + (", ".join(f"{k} {v}" for k, v in sorted(kinds.items())) or "none"),
        "",
        "| Post | Kind | State | Opens (UTC) | Closes (UTC) | Forecast by us |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        ours = "?" if r["ours"] is None else ("yes" if r["ours"] else "**no**")
        lines.append(f"| {r['id']} | {r['kind']} | {r['state']} | {(r['opens'] or '?')[:16]} | {(r['closes'] or '?')[:16]} | {ours} |")
    return lines


def newer_minibench_lines(current: str | int, ahead: int = 15) -> list[str]:
    """Tournament ids after the current MiniBench round that look like MiniBench."""
    try:
        start = int(current)
    except (TypeError, ValueError):
        return [f"- Newer rounds: current round id not numeric ({current}); not checked"]
    found = []
    for tid in range(start + 1, start + 1 + ahead):
        response = requests.get(f"{API}/projects/tournaments/{tid}/", headers=_auth(), timeout=30)
        if response.status_code != 200:
            continue
        data = response.json()
        if "minibench" in f"{data.get('slug', '')} {data.get('name', '')}".lower():
            found.append(f"  - {tid} `{data.get('slug')}`: start {data.get('start_date')}, close {data.get('close_date')}")
    return [f"- Newer MiniBench rounds (ids {start + 1}-{start + ahead}): {len(found) or 'none'}", *found]


RANGE_FIELDS = (("ci_lower", "ci_upper"), ("lower", "upper"), ("score_lower", "score_upper"))


def _entry_user(entry: dict) -> dict:
    user = entry.get("user")
    return user if isinstance(user, dict) else {"id": entry.get("user_id") or user, "username": entry.get("username")}


def standing_row(board: dict, me: dict) -> dict | None:
    """Our leaderboard entry (matched by user id, then username), or None."""
    entries = list(board.get("entries") or [])
    for key in ("userEntry", "user_entry"):
        if isinstance(board.get(key), dict):
            entries.append(board[key])
    for entry in entries:
        user = _entry_user(entry)
        if (me.get("id") and user.get("id") == me.get("id")) or (me.get("username") and user.get("username") == me.get("username")):
            return entry
    return None


def leaderboards(board):  # type: ignore[no-untyped-def]
    """The API may answer one leaderboard, a list of leaderboards, or a list of entries."""
    if not isinstance(board, list):
        return [("", board)]
    if board and all(isinstance(b, dict) and "entries" in b for b in board):
        return [(f", {b.get('name') or b.get('score_type') or 'leaderboard'}", b) for b in board]
    return [("", {"entries": [e for e in board if isinstance(e, dict)]})]


def standing_line(label: str, board: dict | None, me: dict, status: int | None = None) -> str:
    if board is None:
        return f"- {label}: leaderboard not readable (HTTP {status})"
    entry = standing_row(board, me)
    count = len(board.get("entries") or [])
    if entry is None:
        return f"- {label}: not on the leaderboard yet ({count} entries)"
    low, high = next(((entry.get(a), entry.get(b)) for a, b in RANGE_FIELDS if entry.get(a) is not None), (None, None))
    score = entry.get("score")
    text = f"- {label}: rank **{entry.get('rank', '?')}** of {count}, score **{score if score is not None else '?'}**"
    text += f", 95% range {low} to {high}" if low is not None else ", 95% range not given"
    if score is None or low is None:
        text += f" (entry fields: {', '.join(sorted(entry))})"
    return text


def standing_lines(tournaments: list[tuple[str, str | int]], get=requests.get) -> list[str]:  # type: ignore[no-untyped-def]
    response = get(f"{API}/users/me/", headers=_auth(), timeout=30)
    if response.status_code != 200:
        return [f"- Our account: not readable (HTTP {response.status_code})"]
    me = response.json()
    lines = [f"- Our bot's Metaculus username: **{me.get('username')}** (user id {me.get('id')})"]
    for label, tid in tournaments:
        if not str(tid).isdigit():  # a slug: the leaderboard wants the project's number
            found = get(f"{API}/projects/tournaments/{tid}/", headers=_auth(), timeout=30)
            tid = found.json().get("id", tid) if found.status_code == 200 else tid
        response = get(f"{API}/leaderboards/project/{tid}/", headers=_auth(), timeout=60)
        board = response.json() if response.status_code == 200 else None
        for name, one in leaderboards(board):
            lines.append(standing_line(f"{label} ({tid}){name}", one, me, response.status_code))
    return lines


def main(audit: bool = False, standing: bool = False, extra_ids: tuple[str, ...] = (),
         extra_tournaments: tuple[str, ...] = (), check_comment: str = "") -> None:
    sections: list[str] = []
    minibench_id, how = current_minibench()
    sections += [f"**Current MiniBench round: {minibench_id}** (found by {how})", ""]
    seasonal = [("Seasonal tournament", tid) for tid in bot_config.seasonal_tournaments()[:1]]
    seasonal += [("Previous seasonal tournament", tid) for tid in bot_config.seasonal_tournaments()[1:]]
    for label, slug_or_id in (*seasonal, ("MiniBench", minibench_id)):
        sections += [f"## {label} (`{slug_or_id}`)", ""]
        sections += tournament_facts(slug_or_id)
        sections += audit_lines(slug_or_id) if audit else open_question_lines(slug_or_id)
        if audit:
            sections.append("")
            sections += raw_lines(slug_or_id)
        sections.append("")
    if standing:
        sections += ["## Our standing", ""] + standing_lines(
            [*seasonal, ("MiniBench", minibench_id)]
            + [("Tournament", tid) for tid in extra_ids]) + [""]
    for slug_or_id in extra_tournaments:
        sections += [f"## Other tournament (`{slug_or_id}`)", ""] + tournament_facts(slug_or_id)
        sections += [leaderboard_size_line(slug_or_id)] + raw_lines(slug_or_id) + [""]
    if check_comment:
        sections += ["## Comment check", ""] + comment_check_lines(check_comment) + [""]
    if audit:
        sections += ["## MiniBench rounds", ""] + newer_minibench_lines(minibench_id) + [""]
    report = "\n".join(sections)
    print(report)
    summary_path = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as f:
            f.write(report + "\n")


if __name__ == "__main__":
    if not os.getenv("METACULUS_TOKEN"):
        sys.exit("METACULUS_TOKEN is not set")
    extra = os.getenv("STANDING_IDS", "")
    main(audit="--audit" in sys.argv, standing="--standing" in sys.argv,
         extra_ids=tuple(t.strip() for t in extra.split(",") if t.strip().isdigit()),
         extra_tournaments=tuple(t.strip() for t in os.getenv("EXTRA_TOURNAMENTS", "").split(",") if t.strip()),
         check_comment=os.getenv("CHECK_COMMENT", "").strip() if os.getenv("CHECK_COMMENT", "").strip().isdigit() else "")
