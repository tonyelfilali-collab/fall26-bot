"""queue_watchdog.py: cancels only never-started live runs stuck in the queue
over 10 minutes (architect, 30 Oct). Fake run lists only (0 real calls)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import requests

import health_check
import queue_watchdog as qw

NOW = datetime(2026, 10, 30, 9, 30, tzinfo=timezone.utc)


def _at(minutes_ago: int) -> str:
    return (NOW - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


# The 30 Oct stuck job: started_at filled in, but no runner and no step.
NEVER_STARTED = {"status": "queued", "started_at": _at(11), "runner_id": 0, "runner_name": "", "steps": []}
STARTED = {"status": "in_progress", "started_at": _at(11), "runner_id": 1000005966,
           "runner_name": "GitHub Actions 1000005966", "steps": [{"name": "Set up job"}]}


def test_job_started_by_runner_or_steps_not_by_started_at():
    assert not qw.job_started(NEVER_STARTED)
    assert qw.job_started(STARTED)
    assert qw.job_started({"status": "queued", "runner_name": "GitHub Actions 7"})


def test_stuck_runs_started_never_queued_11_cancelled_queued_9_kept():
    runs = [
        {"id": 1, "status": "queued", "created_at": _at(11)},   # never started, 11 min: cancelled
        {"id": 2, "status": "queued", "created_at": _at(9)},    # 9 min: kept
        {"id": 3, "status": "queued", "created_at": _at(30)},   # started (a runner has it): never cancelled
        {"id": 4, "status": "pending", "created_at": _at(30)},  # behind another run in the queue: normal
        {"id": 5, "status": "waiting", "created_at": _at(12)},  # no job created yet: cancelled
        {"id": 6, "status": "in_progress", "created_at": _at(40)},
    ]
    jobs = {1: [NEVER_STARTED], 2: [NEVER_STARTED], 3: [STARTED], 4: [], 5: [], 6: [STARTED]}
    asked = []

    def jobs_of(run_id):  # type: ignore[no-untyped-def]
        asked.append(run_id)
        return jobs[run_id]

    assert qw.stuck_runs(runs, jobs_of, NOW) == [(1, 11), (5, 12)]
    assert 2 not in asked and 4 not in asked and 6 not in asked  # never looked at


class FakeGitHub:
    def __init__(self, runs, jobs, issues=()):  # type: ignore[no-untyped-def]
        self.runs, self.jobs, self.issues, self.posts = runs, jobs, list(issues), []

    def get(self, url, headers=None, params=None, timeout=None):  # type: ignore[no-untyped-def]
        if url.endswith(f"/actions/workflows/{qw.TOURNAMENT_WORKFLOW}/runs"):
            # With a status filter: the stuck-run listing; without: the newest runs (any status).
            body = {"workflow_runs": [r for r in self.runs if "status" not in params or r["status"] == params["status"]]}
        elif url.endswith("/jobs"):
            body = {"jobs": self.jobs[int(url.split("/")[-2])]}
        else:
            assert url.endswith("/issues")
            body = self.issues
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: body)

    def post(self, url, headers=None, json=None, timeout=None):  # type: ignore[no-untyped-def]
        self.posts.append((url, json))
        return SimpleNamespace(raise_for_status=lambda: None)


def test_main_cancels_the_stuck_run_only_and_opens_one_alert_a_day(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    runs = [{"id": 41029354779, "status": "queued", "created_at": _at(11)},
            {"id": 42, "status": "queued", "created_at": _at(25)}]
    gh = FakeGitHub(runs, {41029354779: [NEVER_STARTED], 42: [STARTED]})
    lines = qw.main(NOW, gh.get, gh.post)
    assert lines[0] == "run 41029354779: waited 11 min with no job started; cancelled"
    assert [u for u, _ in gh.posts] == ["https://api.github.com/repos/o/r/actions/runs/41029354779/cancel",
                                        "https://api.github.com/repos/o/r/issues"]
    assert gh.posts[1][1]["title"] == "Queue watchdog cancelled a stuck live run (2026-10-30)"
    assert lines[-1] == "Alert issue opened"
    # Later the same UTC day: the issue is open already, so no second one.
    again = FakeGitHub(runs, {41029354779: [NEVER_STARTED], 42: [STARTED]}, issues=[{"title": gh.posts[1][1]["title"]}])
    qw.main(NOW, again.get, again.post)
    assert [u for u, _ in again.posts] == ["https://api.github.com/repos/o/r/actions/runs/41029354779/cancel"]


def test_main_does_nothing_when_nothing_is_stuck(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    gh = FakeGitHub([{"id": 2, "status": "queued", "created_at": _at(9)}], {2: [NEVER_STARTED]})
    assert qw.main(NOW, gh.get, gh.post) == ["No stuck tournament run (1 queued/waiting, none over 10 min with no job started)"]
    assert gh.posts == []


def test_workflow_has_its_own_queue_and_only_the_rights_it_needs():
    text = Path(".github/workflows/queue_watchdog.yaml").read_text()
    assert "group: queue-watchdog" in text and "group: forecast-bot" not in text
    assert "workflow_dispatch:" in text and "schedule:" in text
    assert "actions: write" in text and "issues: write" in text and "secrets." not in text
    assert "python queue_watchdog.py" in text


def test_health_red_when_no_live_run_started_in_45_minutes():
    runs = [
        {"id": 3, "created_at": _at(40)},  # the stuck one: never started
        {"id": 2, "created_at": _at(50)},  # started 50 min ago
        {"id": 1, "created_at": _at(200)},  # too old to look at
    ]
    jobs = {3: [NEVER_STARTED], 2: [dict(STARTED, started_at=_at(50))], 1: [STARTED]}
    last = health_check.last_started_run(runs, lambda i: jobs[i], NOW)
    assert last == NOW - timedelta(minutes=50)
    red = health_check.Report()
    health_check.check_recent_start(last, NOW, red)
    assert red.red == ["No live tournament run has started in the last 45 minutes (last start 50 min ago)"]
    ok = health_check.Report()
    health_check.check_recent_start(NOW - timedelta(minutes=12), NOW, ok)
    assert ok.red == [] and ok.ok == ["Last live tournament run started 12 min ago"]
    none = health_check.Report()
    health_check.check_recent_start(health_check.last_started_run([], lambda i: [], NOW), NOW, none)
    assert none.red == ["No live tournament run has started in the last 45 minutes"]


def test_health_skips_the_log_of_a_run_cancelled_before_it_started(monkeypatch):
    # 30 Oct: a never-started run has no log (HTTP 404), which broke the Claude and AskNews 402 checks.
    runs = [{"id": 1, "status": "completed"}, {"id": 2, "status": "completed"}]
    jobs = {1: [dict(NEVER_STARTED, id=11, status="completed")], 2: [dict(STARTED, id=22, status="completed")]}
    read = []

    def job_log(job_id):  # type: ignore[no-untyped-def]
        read.append(job_id)
        return "log"

    monkeypatch.setattr(health_check, "recent_runs", lambda since: runs)
    monkeypatch.setattr(health_check, "run_jobs", lambda run_id: jobs[run_id])
    monkeypatch.setattr(health_check, "job_log", job_log)
    monkeypatch.setattr(health_check.claude_health, "run_from_log", lambda text: {"mode": "full"})
    assert health_check.frontier_runs(NOW) == [{"mode": "full"}]
    assert read == [22]


def _refusing_post(gh, refuse):  # type: ignore[no-untyped-def]
    """gh.post, but URLs ending in one of `refuse` answer HTTP 409."""
    import requests

    def post(url, headers=None, json=None, timeout=None):  # type: ignore[no-untyped-def]
        gh.posts.append((url, json))
        if url.endswith(refuse):
            error = requests.HTTPError("409")
            error.response = SimpleNamespace(status_code=409)

            def boom():
                raise error
            return SimpleNamespace(raise_for_status=boom)
        return SimpleNamespace(raise_for_status=lambda: None)
    return post


def test_plain_cancel_refused_then_force_cancel(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    gh = FakeGitHub([{"id": 7, "status": "queued", "created_at": _at(18)}], {7: []})
    lines = qw.main(NOW, gh.get, _refusing_post(gh, ("/cancel",)))
    assert lines[0] == "run 7: waited 18 min with no job started; cancelled with force-cancel (plain cancel: HTTP 409)"
    assert [u for u, _ in gh.posts][:2] == ["https://api.github.com/repos/o/r/actions/runs/7/cancel",
                                            "https://api.github.com/repos/o/r/actions/runs/7/force-cancel"]


def test_both_refused_says_cancel_failed_with_codes(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    gh = FakeGitHub([{"id": 7, "status": "queued", "created_at": _at(18)}], {7: []})
    lines = qw.main(NOW, gh.get, _refusing_post(gh, ("/cancel", "/force-cancel")))
    assert lines[0] == "run 7: waited 18 min with no job started; cancel failed (HTTP 409; force-cancel: HTTP 409)"


# 16 Nov ghost runs: GitHub refused both cancels (409) while newer live runs kept finishing.
def _done(minutes_ago: int) -> dict:
    return dict(STARTED, status="completed", started_at=_at(minutes_ago))


def _ghost_case(newer_runs, jobs, refuse=("/cancel", "/force-cancel"), monkeypatch=None):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    runs = [{"id": 7, "status": "queued", "created_at": _at(40)}] + newer_runs
    gh = FakeGitHub(runs, {7: [], **jobs})
    if refuse == "403":
        import requests

        def post(url, headers=None, json=None, timeout=None):  # type: ignore[no-untyped-def]
            gh.posts.append((url, json))
            if "/actions/runs/" in url:
                error = requests.HTTPError("403")
                error.response = SimpleNamespace(status_code=403)

                def boom():
                    raise error
                return SimpleNamespace(raise_for_status=boom)
            return SimpleNamespace(raise_for_status=lambda: None)
        return qw.main(NOW, gh.get, post)
    return qw.main(NOW, gh.get, _refusing_post(gh, refuse))


def _red(lines) -> bool:  # type: ignore[no-untyped-def]
    return any("cancel failed" in line for line in lines)  # the __main__ rule


def test_both_409_but_queue_moving_is_a_warning_not_red(monkeypatch):
    newer = [{"id": 8, "status": "completed", "created_at": _at(30)},
             {"id": 9, "status": "completed", "created_at": _at(10)}]
    lines = _ghost_case(newer, {8: [_done(29)], 9: [_done(9)]}, monkeypatch=monkeypatch)
    assert lines[0] == ("run 7: waited 40 min with no job started; cancel refused (HTTP 409; force-cancel: HTTP 409); "
                        "WARNING: the queue is moving (a newer live run started and finished; last live start 9 min ago)")
    assert not _red(lines)
    assert lines[-1] == "Alert issue opened"  # the once-a-day issue is kept


def test_both_409_no_newer_run_finished_stays_red(monkeypatch):
    # The newer run is still running (not finished): not proof the queue moves.
    newer = [{"id": 8, "status": "in_progress", "created_at": _at(10)}]
    lines = _ghost_case(newer, {8: [dict(STARTED, started_at=_at(9))]}, monkeypatch=monkeypatch)
    assert lines[0].endswith(qw.REFUSED_409) and _red(lines)


def test_both_409_no_live_start_in_30_min_stays_red(monkeypatch):
    # A newer run finished, but the last live start was 35 min ago.
    newer = [{"id": 8, "status": "completed", "created_at": _at(36)}]
    lines = _ghost_case(newer, {8: [_done(35)]}, monkeypatch=monkeypatch)
    assert lines[0].endswith(qw.REFUSED_409) and _red(lines)


def test_other_error_code_stays_red_even_when_queue_moving(monkeypatch):
    newer = [{"id": 8, "status": "completed", "created_at": _at(10)}]
    lines = _ghost_case(newer, {8: [_done(9)]}, refuse="403", monkeypatch=monkeypatch)
    assert lines[0].endswith("cancel failed (HTTP 403; force-cancel: HTTP 403)") and _red(lines)


def test_older_finished_run_does_not_count_as_newer(monkeypatch):
    # Finished, started recently, but created BEFORE the stuck run (e.g. the 16:52 run that ran at 18:00).
    older = [{"id": 6, "status": "completed", "created_at": _at(50)}]
    lines = _ghost_case(older, {6: [_done(5)]}, monkeypatch=monkeypatch)
    assert _red(lines)


class FlakyGitHub(FakeGitHub):
    """Answers the first `fails` reads with `error` (4 Dec: GitHub "Incident with Actions")."""

    def __init__(self, fails, error, *args):  # type: ignore[no-untyped-def]
        super().__init__(*args)
        self.fails, self.error, self.reads = fails, error, 0

    def get(self, url, headers=None, params=None, timeout=None):  # type: ignore[no-untyped-def]
        self.reads += 1
        if self.reads <= self.fails:
            if isinstance(self.error, int):
                error = requests.HTTPError(str(self.error))
                error.response = SimpleNamespace(status_code=self.error)

                def boom():  # type: ignore[no-untyped-def]
                    raise error
                return SimpleNamespace(raise_for_status=boom, json=lambda: {})
            raise self.error
        return super().get(url, headers, params, timeout)


def _flaky(monkeypatch, fails, error):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    return FlakyGitHub(fails, error, [{"id": 2, "status": "queued", "created_at": _at(9)}], {2: [NEVER_STARTED]})


def test_github_server_error_twice_then_ok_is_retried_and_green(monkeypatch):
    gh, waits = _flaky(monkeypatch, 2, 502), []
    assert qw.main(NOW, gh.get, gh.post, sleep=waits.append) == [
        "No stuck tournament run (1 queued/waiting, none over 10 min with no job started)"]
    assert waits == [5, 15]


def test_no_answer_is_retried_too(monkeypatch):
    gh, waits = _flaky(monkeypatch, 1, requests.ConnectionError("reset")), []
    assert qw.main(NOW, gh.get, gh.post, sleep=waits.append)[0].startswith("No stuck tournament run")
    assert waits == [5]


def test_server_error_three_times_names_the_code_and_the_call(monkeypatch):
    gh, waits = _flaky(monkeypatch, 3, 503), []
    try:
        qw.main(NOW, gh.get, gh.post, sleep=waits.append)
    except qw.GitHubReadFailed as e:
        assert str(e) == f"HTTP 503 on actions/workflows/{qw.TOURNAMENT_WORKFLOW}/runs, 3 tries"
    else:
        raise AssertionError("expected GitHubReadFailed")
    assert waits == [5, 15]


def test_client_error_is_not_retried(monkeypatch):
    gh, waits = _flaky(monkeypatch, 1, 404), []
    try:
        qw.main(NOW, gh.get, gh.post, sleep=waits.append)
    except qw.GitHubReadFailed as e:
        assert str(e).startswith("HTTP 404 on ") and str(e).endswith(", 1 try")
    else:
        raise AssertionError("expected GitHubReadFailed")
    assert waits == []


# 22 Dec: never-started runs created more than 7 days ago are left alone.
def test_old_ghost_run_only_gets_a_log_line(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    ghost = {"id": 45649347950, "status": "queued", "created_at": _at(8 * 24 * 60)}  # 8 days
    gh = FakeGitHub([ghost], {45649347950: []})
    lines = qw.main(NOW, gh.get, gh.post, notify=lambda *a: (_ for _ in ()).throw(AssertionError("no issue")))
    assert lines == ["run 45649347950: never started, created 8 days ago (over 7 days): left alone (no cancel, no issue)",
                     "No stuck tournament run (1 queued/waiting, none over 10 min with no job started except 1 older "
                     "than 7 days)"]
    assert gh.posts == []  # no cancel, no force-cancel, no issue
    assert not _red(lines) and not any("WARNING:" in line for line in lines)


def test_fresh_stuck_run_still_cancelled_next_to_an_old_ghost(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    runs = [{"id": 1, "status": "queued", "created_at": _at(30 * 24 * 60)},  # 30 days: left alone
            {"id": 2, "status": "queued", "created_at": _at(7 * 24 * 60 - 1)},  # just under 7 days: still handled
            {"id": 3, "status": "queued", "created_at": _at(11)}]
    gh = FakeGitHub(runs, {1: [], 2: [NEVER_STARTED], 3: [NEVER_STARTED]})
    lines = qw.main(NOW, gh.get, gh.post)
    assert lines[0].startswith("run 1: never started, created 30 days ago")
    assert [u for u, _ in gh.posts] == ["https://api.github.com/repos/o/r/actions/runs/2/cancel",
                                        "https://api.github.com/repos/o/r/actions/runs/3/cancel",
                                        "https://api.github.com/repos/o/r/issues"]
    assert "run 1" not in gh.posts[-1][1]["body"]  # the issue lists only the runs it acted on
    assert lines[-1] == "Alert issue opened"
