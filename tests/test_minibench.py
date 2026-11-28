"""MiniBench rollover (minibench.py) with fake Metaculus API replies."""
from __future__ import annotations

from datetime import datetime, timezone

import health_check
from gemini_budget import MemoryStore
from minibench import SCAN_WINDOW, current_minibench, current_minibench_id

NOW = datetime(2026, 10, 12, 12, tzinfo=timezone.utc)
OLD_ROUND = {"id": 33125, "slug": "minibench", "name": "MiniBench",
             "start_date": "2026-09-21T00:00:00Z", "close_date": "2026-10-09T00:00:00Z"}
NEW_ROUND = {"id": 33160, "slug": "minibench-2026-10-09", "name": "MiniBench",
             "start_date": "2026-10-09T00:00:00Z", "close_date": "2026-10-30T00:00:00Z"}
OTHER = {"id": 33130, "slug": "some-other-series", "name": "Something else",
         "start_date": "2026-09-28T00:00:00Z", "close_date": "2027-03-05T00:00:00Z"}


def fake(tournaments: dict):
    """tournaments: path key (slug or id) -> tournament JSON; anything else is a 404."""
    calls = []

    def fetch(path):
        calls.append(path)
        key = path.removeprefix("projects/tournaments/").rstrip("/")
        return tournaments.get(key)

    fetch.calls = calls
    return fetch


def no_pause(_seconds):
    return None


def test_current_round_by_slug_plus_a_small_scan():
    fetch = fake({"minibench": OLD_ROUND})
    store = MemoryStore()
    assert current_minibench(fetch, datetime(2026, 9, 28, tzinfo=timezone.utc), store, no_pause)[0] == 33125
    assert fetch.calls[0] == "projects/tournaments/minibench/"
    assert len(fetch.calls) == 1 + SCAN_WINDOW  # every run looks at the next ids
    assert store.load()["id"] == 33125


def test_slug_moved_to_the_new_round():
    fetch = fake({"minibench": {**NEW_ROUND, "slug": "minibench"}})
    assert current_minibench_id(fetch, NOW, MemoryStore()) == 33160


def test_new_round_while_the_old_one_is_still_running_by_its_dates():
    # 5 Oct: the old round runs to 9 Oct and keeps the slug; a new round with a
    # new id has started. The newest running round wins (the old one's
    # questions are over).
    oct5 = datetime(2026, 10, 5, 12, tzinfo=timezone.utc)
    early = {**NEW_ROUND, "id": 33135, "start_date": "2026-10-05T00:00:00Z"}
    store = MemoryStore({"id": 33125, "max_seen": 33125})
    fetch = fake({"minibench": OLD_ROUND, "33125": OLD_ROUND, "33130": OTHER, "33135": early})
    tournament_id, how = current_minibench(fetch, oct5, store, no_pause)
    assert tournament_id == 33135 and "scan" in how
    assert store.load()["id"] == 33135 and store.load()["max_seen"] == 33135


def test_upcoming_round_found_before_it_starts_then_used_at_start():
    oct4 = datetime(2026, 10, 4, 12, tzinfo=timezone.utc)
    upcoming = {**NEW_ROUND, "id": 33135, "start_date": "2026-10-05T00:00:00Z"}
    store = MemoryStore({"id": 33125, "max_seen": 33125})
    tournaments = {"minibench": OLD_ROUND, "33125": OLD_ROUND, "33135": upcoming}
    assert current_minibench(fake(tournaments), oct4, store, no_pause)[0] == 33125  # not started yet
    assert store.load()["next_id"] == 33135
    # The first run after it starts: the remembered next round, found without a new scan hit.
    oct5 = datetime(2026, 10, 5, 0, 10, tzinfo=timezone.utc)
    tournament_id, how = current_minibench(fake(tournaments), oct5, store, no_pause)
    assert tournament_id == 33135 and how == "remembered next round"


def test_scan_moves_up_as_new_ids_appear():
    store = MemoryStore({"id": 33125, "max_seen": 33125})
    first = fake({"minibench": OLD_ROUND, "33130": OTHER})
    current_minibench(first, NOW, store, no_pause)
    assert store.load()["max_seen"] == 33130
    second = fake({"minibench": OLD_ROUND})
    current_minibench(second, NOW, store, no_pause)
    assert second.calls[-SCAN_WINDOW] == "projects/tournaments/33131/"  # starts above the highest seen


def test_lookup_failure_falls_back_to_the_slug():
    assert current_minibench(fake({}), NOW, MemoryStore(), no_pause)[0] == "minibench"


def test_health_warns_not_red_when_minibench_is_quiet():
    report = health_check.Report()
    health_check.check_minibench_activity(0, report)
    assert report.warnings and not report.red
    ok = health_check.Report()
    health_check.check_minibench_activity(4, ok)
    assert ok.ok and not ok.warnings and not ok.red


class DateOnlyApi:
    """Fake Metaculus: like the real API, open_time_lt is cut to a date (open before 00:00 UTC that day)."""

    def __init__(self, open_times):  # type: ignore[no-untyped-def]
        self.open_times, self.filters = open_times, []

    async def get_questions_matching_filter(self, api_filter, error_if_question_target_missed=True):  # type: ignore[no-untyped-def]
        from types import SimpleNamespace

        self.filters.append(api_filter)
        cut = api_filter.open_time_lt
        midnight = cut.replace(hour=0, minute=0, second=0, microsecond=0) if cut else None
        return [SimpleNamespace(id_of_question=i, id_of_post=i) for i, opened in self.open_times.items()
                if midnight is None or opened < midnight]


def test_minibench_round_opened_today_counts_as_active():
    # 2 Nov: round 33135 opened at 00:52 UTC; the 06:06 health run warned "no open questions" (then a 3-day window).
    now = datetime(2026, 11, 2, 6, 6, tzinfo=timezone.utc)
    api = DateOnlyApi({46368: datetime(2026, 11, 2, 0, 52, tzinfo=timezone.utc),
                       46369: datetime(2026, 11, 2, 1, 12, tzinfo=timezone.utc)})
    assert health_check.minibench_recently_open(33135, now, client=api) == 2
    assert all(f.open_time_lt is None for f in api.filters)
    report = health_check.Report()
    health_check.check_minibench_activity(health_check.minibench_recently_open(33135, now, client=api), report)
    assert report.ok == ["MiniBench had 2 open question(s) in the last 10 days"] and not report.warnings
    quiet = health_check.Report()
    health_check.check_minibench_activity(health_check.minibench_recently_open(33135, now, client=DateOnlyApi({})), quiet)
    assert quiet.warnings and not quiet.ok


# Architect, 28 Nov: warn only when the round has ended with no new round found,
# or after 10+ days with no open MiniBench question (the second week of a round
# usually has none: round 33169, 59 questions, ends 4 Dec).
ROUND_END = datetime(2026, 12, 4, tzinfo=timezone.utc)


def test_quiet_week_inside_a_running_round_is_not_a_warning():
    # 28 Nov: last question seen open 18 Nov, round runs to 4 Dec -> questions open in the 10-day window.
    now = datetime(2026, 11, 28, 15, 54, tzinfo=timezone.utc)
    report = health_check.Report()
    health_check.check_minibench_activity(3, report, ROUND_END, now, 33169)
    assert report.ok == ["MiniBench had 3 open question(s) in the last 10 days"] and not report.warnings


def test_ten_quiet_days_warn():
    report = health_check.Report()
    health_check.check_minibench_activity(0, report, ROUND_END, datetime(2026, 11, 29, 6, tzinfo=timezone.utc), 33169)
    assert report.warnings == ["MiniBench has had no open questions for 10 days (new round not found, or a pause)"]
    assert not report.red


def test_round_ended_without_a_new_round_warns_even_with_recent_questions():
    report = health_check.Report()
    health_check.check_minibench_activity(5, report, ROUND_END, datetime(2026, 12, 4, 6, tzinfo=timezone.utc), 33169)
    assert report.warnings == ["MiniBench round 33169 ended 2026-12-04 and no new round was found"]
    assert not report.ok and not report.red


def test_unknown_round_end_uses_the_ten_day_rule_only():
    now = datetime(2026, 12, 10, tzinfo=timezone.utc)
    busy = health_check.Report()
    health_check.check_minibench_activity(2, busy, None, now, "minibench")
    assert busy.ok and not busy.warnings
    quiet = health_check.Report()
    health_check.check_minibench_activity(0, quiet, None, now, "minibench")
    assert quiet.warnings and not quiet.red


def test_window_is_ten_days():
    now = datetime(2026, 11, 28, 6, tzinfo=timezone.utc)
    api = DateOnlyApi({})
    health_check.minibench_recently_open(33169, now, client=api)
    assert all(f.close_time_gt == datetime(2026, 11, 18, 6, tzinfo=timezone.utc) for f in api.filters)


def test_round_end_read_from_the_tournament_and_never_raises():
    assert health_check.minibench_round_end(33169, lambda path: {"id": 33169, "close_date": "2026-12-04T00:00:00Z"}) == ROUND_END
    assert health_check.minibench_round_end(33169, lambda path: None) is None

    def broken(path):  # type: ignore[no-untyped-def]
        raise RuntimeError("down")

    assert health_check.minibench_round_end(33169, broken) is None
