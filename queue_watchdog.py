"""
Queue watchdog (architect, 30 Oct; Tier A, never touches forecasting code).

On 30 Oct a live tournament run sat "queued" from 08:52 to 10:42 UTC with no
runner, and every newer run waiting behind it in the forecast-bot queue was
replaced. This script, run every 10 minutes by queue_watchdog.yaml (its own
concurrency group), lists the tournament workflow's runs that are "queued"
or "waiting" and cancels each one that has waited more than 10 minutes with
NO job started (no runner, no step).

A GitHub read that fails with a server error (5xx), 429 or no answer is tried
up to 3 times (waits 5 s, 15 s; 4 Dec: GitHub "Incident with Actions"); if it
still fails, the log names the HTTP code and the call.

If GitHub refuses the plain cancel (16 Nov: HTTPError on every try for 30
minutes), it force-cancels; the log gives the HTTP codes.

When GitHub refuses BOTH with HTTP 409 (16 Nov: a ghost run with no job that
GitHub won't cancel) while the queue is moving (a newer live run has started
and finished since the stuck one was queued, and a live run started in the
last 30 minutes), it is a WARNING, not red (architect, 16 Nov): the stuck run
blocks nothing. Any other refusal, or no live run started in 30 minutes,
stays red. The once-a-day alert issue is kept either way.

A never-started run created more than 7 days ago (architect, 22 Dec: two November
ghost runs GitHub won't cancel opened an issue every night) gets one log line
only: no cancel attempt, no issue, no warning, never red.

Standing rule (pre-approved): it may cancel only never-started runs of the
live tournament workflow. A started run, or a run "pending" behind another
run in the queue (normal), is never touched. When it cancels anything it
opens an alert issue (once a UTC day; GitHub emails Tony). The job log shows
run ids and wait times only.

    GITHUB_TOKEN=... GITHUB_REPOSITORY=... poetry run python queue_watchdog.py
"""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import requests

TOURNAMENT_WORKFLOW = "run_bot_on_tournament.yaml"
STUCK_AFTER = timedelta(minutes=10)
# "pending" = waiting for the run ahead in the forecast-bot queue: normal, never cancelled.
STUCK_STATUSES = ("queued", "waiting")
API = "https://api.github.com"
# Both cancels refused with this text = GitHub's "conflict": the run can't be cancelled now.
REFUSED_409 = "cancel failed (HTTP 409; force-cancel: HTTP 409)"
# The queue counts as moving only if a live run started within this time.
RECENT_START = timedelta(minutes=30)
# Newest live runs looked at for "is the queue moving" (10 min apart: ~100 min).
RECENT_RUNS = 10
# A read GitHub answers with a server error (5xx), 429 or no answer at all is tried again after these
# waits (seconds). 4 Dec: an "Incident with Actions" made single reads fail, so the watchdog went red
# though nothing was stuck that it could act on.
RETRY_WAITS = (5, 15)
# A never-started run older than this is left alone: one log line, no cancel, no issue, never red (22 Dec).
IGNORE_AFTER = timedelta(days=7)


class GitHubReadFailed(Exception):
    """A GitHub read still failed after the retries; the text says which code and which call."""


def _parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def job_started(job: dict) -> bool:
    """A runner picked the job up. GitHub fills started_at even for a job that
    never left the queue (30 Oct), so the runner and the steps decide."""
    return job.get("status") == "in_progress" or bool(job.get("runner_name")) or bool(job.get("runner_id")) \
        or bool(job.get("steps"))


def stuck_runs(runs: list[dict], jobs_of: Callable[[int], list[dict]], now: datetime) -> list[tuple[int, int]]:
    """(run id, minutes waited) for each queued/waiting run older than 10
    minutes with no job started."""
    stuck = []
    for run in runs:
        if run.get("status") not in STUCK_STATUSES or not run.get("created_at"):
            continue
        waited = now - _parse_time(run["created_at"])
        if waited <= STUCK_AFTER:
            continue
        if any(job_started(job) for job in jobs_of(run["id"])):
            continue
        stuck.append((run["id"], int(waited.total_seconds() // 60)))
    return stuck


def _failure(e: Exception) -> str:
    status = getattr(getattr(e, "response", None), "status_code", None)
    return f"HTTP {status}" if status else type(e).__name__


def cancel_run(run_id: int, post: Callable[..., Any], headers: dict, repo: str) -> str:
    """Cancel, and if GitHub refuses (16 Nov: a run with no job never took the
    plain cancel, 4 tries over 30 min), force-cancel. Returns the log text;
    "cancel failed" only when both were refused."""
    try:
        post(f"{API}/repos/{repo}/actions/runs/{run_id}/cancel", headers=headers, timeout=30).raise_for_status()
        return "cancelled"
    except Exception as e:
        plain = _failure(e)
    try:
        post(f"{API}/repos/{repo}/actions/runs/{run_id}/force-cancel", headers=headers, timeout=30).raise_for_status()
        return f"cancelled with force-cancel (plain cancel: {plain})"
    except Exception as e:
        return f"cancel failed ({plain}; force-cancel: {_failure(e)})"


def queue_moving(stuck_created: datetime, recent: list[dict], jobs_of: Callable[[int], list[dict]],
                 now: datetime) -> tuple[bool, int | None]:
    """(moving, minutes since the last live run start). Moving = a live run
    created after the stuck one has started and finished, AND a live run
    started in the last 30 minutes."""
    newer_finished, last_start = False, None
    for run in recent:
        if run.get("status") not in ("in_progress", "completed") or not run.get("created_at"):
            continue
        started = [job for job in jobs_of(run["id"]) if job_started(job)]
        if not started:
            continue
        for job in started:
            if job.get("started_at"):
                at = _parse_time(job["started_at"])
                last_start = at if last_start is None else max(last_start, at)
        if run["status"] == "completed" and _parse_time(run["created_at"]) > stuck_created:
            newer_finished = True
    minutes = None if last_start is None else int((now - last_start).total_seconds() // 60)
    return newer_finished and last_start is not None and now - last_start <= RECENT_START, minutes


def open_alert_issue(title: str, body: str, get: Callable[..., Any], post: Callable[..., Any],
                     headers: dict, repo: str) -> bool:
    """ensemble.open_alert_issue without its imports (this workflow installs
    requests only): no new issue if an open one has this title. Never raises."""
    try:
        existing = get(f"{API}/repos/{repo}/issues", headers=headers, params={"state": "open", "per_page": 100}, timeout=30)
        existing.raise_for_status()
        if any(issue.get("title") == title for issue in existing.json()):
            return False
        post(f"{API}/repos/{repo}/issues", headers=headers, json={"title": title, "body": body}, timeout=30).raise_for_status()
        return True
    except Exception:
        return False


def _retryable(e: Exception) -> bool:
    status = getattr(getattr(e, "response", None), "status_code", None)
    if status is not None:
        return status >= 500 or status == 429
    return isinstance(e, (requests.ConnectionError, requests.Timeout))


def main(now: datetime | None = None, get: Callable[..., Any] = requests.get,
         post: Callable[..., Any] = requests.post, notify: Callable[[str, str], bool] | None = None,
         sleep: Callable[[float], None] = time.sleep) -> list[str]:
    now = now or datetime.now(timezone.utc)
    repo = os.environ["GITHUB_REPOSITORY"]
    headers = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"}

    def api(path: str, **params: Any) -> dict:
        for attempt in range(len(RETRY_WAITS) + 1):
            try:
                response = get(f"{API}/repos/{repo}/{path}", headers=headers, params=params, timeout=30)
                response.raise_for_status()
                return response.json()
            except Exception as e:
                if attempt == len(RETRY_WAITS) or not _retryable(e):
                    # Path and HTTP code only (run ids are already public in the log).
                    tries = "1 try" if attempt == 0 else f"{attempt + 1} tries"
                    raise GitHubReadFailed(f"{_failure(e)} on {path}, {tries}") from e
                sleep(RETRY_WAITS[attempt])
        raise AssertionError("unreachable")

    runs: list[dict] = []
    for status in STUCK_STATUSES:
        runs += api(f"actions/workflows/{TOURNAMENT_WORKFLOW}/runs", status=status, per_page=50)["workflow_runs"]
    jobs_of = lambda run_id: api(f"actions/runs/{run_id}/jobs")["jobs"]  # noqa: E731
    stuck = stuck_runs(runs, jobs_of, now)
    created = {run["id"]: _parse_time(run["created_at"]) for run in runs if run.get("created_at")}
    old = [(run_id, minutes) for run_id, minutes in stuck if now - created[run_id] > IGNORE_AFTER]
    stuck = [(run_id, minutes) for run_id, minutes in stuck if now - created[run_id] <= IGNORE_AFTER]
    ignored = [f"run {run_id}: never started, created {minutes // 1440} days ago (over {IGNORE_AFTER.days} days): "
               "left alone (no cancel, no issue)" for run_id, minutes in old]
    lines: list[str] = []
    recent: list[dict] | None = None
    for run_id, minutes in stuck:
        result = cancel_run(run_id, post, headers, repo)
        if result == REFUSED_409:
            if recent is None:
                recent = api(f"actions/workflows/{TOURNAMENT_WORKFLOW}/runs", per_page=RECENT_RUNS)["workflow_runs"]
            moving, since = queue_moving(created[run_id], recent, jobs_of, now)
            if moving:
                result = (f"cancel refused (HTTP 409; force-cancel: HTTP 409); WARNING: the queue is moving "
                          f"(a newer live run started and finished; last live start {since} min ago)")
        lines.append(f"run {run_id}: waited {minutes} min with no job started; " + result)
    if not stuck:
        lines.append(f"No stuck tournament run ({len(runs)} queued/waiting, none over 10 min with no job started"
                     + (f" except {len(old)} older than {IGNORE_AFTER.days} days)" if old else ")"))
    else:
        notify = notify or (lambda title, body: open_alert_issue(title, body, get, post, headers, repo))
        today = now.date().isoformat()
        opened = notify(f"Queue watchdog cancelled a stuck live run ({today})",
                        "Never-started runs of the live tournament workflow, cancelled by the queue watchdog "
                        "(queue_watchdog.yaml) so the queue can move:\n\n" + "\n".join(f"- {line}" for line in lines))
        lines.append("Alert issue opened" if opened else "Alert issue already open today (or not opened)")
    return ignored + lines


if __name__ == "__main__":
    try:
        output = main()
        failed = any("cancel failed" in line for line in output)
    except GitHubReadFailed as e:
        output, failed = [f"Queue watchdog could not run (GitHub read failed: {e})"], True
    except Exception as e:
        output, failed = [f"Queue watchdog could not run ({type(e).__name__})"], True
    text = "\n".join(output)
    print(text)
    for line in output:
        if "WARNING:" in line:
            print(f"::warning title=Queue watchdog::{line}")
    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("## Queue watchdog\n\n" + "\n".join(f"- {line}" for line in output) + "\n")
    sys.exit(1 if failed else 0)
