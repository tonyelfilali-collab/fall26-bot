"""MiniBench rollover (minibench.py) with fake Metaculus API replies."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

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


# Architect, 28 Nov: quiet while a round runs (its second week usually has no
# questions: round 33169, 59 questions, ends 4 Dec). Warn only when the current
# round's end date passed more than 48 hours ago and no new round has been found.
ROUND_END = datetime(2026, 12, 4, tzinfo=timezone.utc)


def test_running_round_with_no_open_questions_for_16_days_is_no_warning():
    # Last question open 18 Nov; 16 days later the round is still running (ends 4 Dec 00:00).
    now = datetime(2026, 12, 3, 23, tzinfo=timezone.utc)
    report = health_check.Report()
    health_check.check_minibench_activity(report, ROUND_END, now, 33169)
    assert report.ok == ["MiniBench round 33169 runs until 2026-12-04"] and not report.warnings and not report.red


def test_end_date_plus_49_hours_without_a_new_round_warns():
    report = health_check.Report()
    health_check.check_minibench_activity(report, ROUND_END, ROUND_END + timedelta(hours=49), 33169)
    assert report.warnings == ["MiniBench round 33169 ended 2026-12-04 (over 48 hours ago) and no new round was found"]
    assert not report.ok and not report.red


def test_new_round_found_is_no_warning():
    late = ROUND_END + timedelta(hours=49)
    # Found and running: current_minibench returns it, with its own future end date.
    running = health_check.Report()
    health_check.check_minibench_activity(running, datetime(2026, 12, 25, tzinfo=timezone.utc), late, 33180)
    assert running.ok and not running.warnings
    # Found but not started yet: next_id in status/minibench.json.
    upcoming = health_check.Report()
    health_check.check_minibench_activity(upcoming, ROUND_END, late, 33169, next_round=33180)
    assert upcoming.ok == ["MiniBench round 33169 ended 2026-12-04; next round 33180 found"] and not upcoming.warnings


def test_inside_the_48_hours_after_the_end_is_no_warning():
    report = health_check.Report()
    health_check.check_minibench_activity(report, ROUND_END, ROUND_END + timedelta(hours=47), 33169)
    assert report.ok and not report.warnings


def test_unreadable_end_date_is_no_warning():
    report = health_check.Report()
    health_check.check_minibench_activity(report, None, ROUND_END + timedelta(days=30), "minibench")
    assert report.ok == ["MiniBench round minibench: end date not readable (no warning)"] and not report.warnings


def test_round_end_read_from_the_tournament_and_never_raises():
    assert health_check.minibench_round_end(33169, lambda path: {"id": 33169, "close_date": "2026-12-04T00:00:00Z"}) == ROUND_END
    assert health_check.minibench_round_end(33169, lambda path: None) is None

    def broken(path):  # type: ignore[no-untyped-def]
        raise RuntimeError("down")

    assert health_check.minibench_round_end(33169, broken) is None


def test_next_round_read_from_the_status_file():
    assert health_check.minibench_next_round(33169, MemoryStore({"id": 33169, "next_id": 33180})) == 33180
    assert health_check.minibench_next_round(33169, MemoryStore({"id": 33169, "next_id": 33169})) is None  # not newer
    assert health_check.minibench_next_round(33169, MemoryStore({"id": 33169})) is None
    assert health_check.minibench_next_round("minibench", MemoryStore({"next_id": 33180})) == 33180

    class Broken:
        def load(self):  # type: ignore[no-untyped-def]
            raise RuntimeError("down")

    assert health_check.minibench_next_round(33169, Broken()) is None
