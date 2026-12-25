"""Spring 2027 readiness (architect, 18 Dec): one seasonal setting, the daily watch,
the 6 Jan survey reminder. No network: every fetch is faked."""
from __future__ import annotations

import io
import zipfile

import pytest

import bot_config
import health_check
import spring_watch
import standings

SPRING = {"id": 33300, "slug": "spring-futureeval-2027", "name": "Spring 2027 FutureEval Bot Tournament",
          "start_date": "2027-01-06T00:00:00Z"}
FALL = {"id": 33121, "slug": "fall-futureeval-2026", "name": "Fall 2026 FutureEval Bot Tournament"}
CUP = {"id": 33400, "slug": "metaculus-cup-spring-2027", "name": "Metaculus Cup Spring 2027"}


@pytest.fixture
def on_fall(monkeypatch):
    monkeypatch.setattr(bot_config, "SEASONAL_TOURNAMENT", bot_config.FALL_2026_SLUG)
    monkeypatch.setattr(bot_config, "PREVIOUS_SEASONAL_TOURNAMENT", None)


@pytest.fixture
def on_spring(monkeypatch):
    monkeypatch.setattr(bot_config, "SEASONAL_TOURNAMENT", "spring-futureeval-2027")
    monkeypatch.setattr(bot_config, "PREVIOUS_SEASONAL_TOURNAMENT", bot_config.FALL_2026_SLUG)


# ------------------------------------------------------------ the one setting


def test_settings_today_spring_first_and_fall_still_on():
    # architect, 25 Dec: switched to Spring 2027 (id 33232); Fall stays on.
    assert bot_config.SEASONAL_TOURNAMENT == "spring-futureeval-2027"
    assert bot_config.PREVIOUS_SEASONAL_TOURNAMENT == "fall-futureeval-2026"
    assert bot_config.seasonal_tournaments() == ("spring-futureeval-2027", "fall-futureeval-2026")
    assert bot_config.CLAUDE_BUDGET_PER_CYCLE == 200.0  # architect, 18 Dec: kept, paced to 18 Jan


def test_after_the_switch_spring_first_and_fall_stays_on(on_spring):
    assert bot_config.seasonal_tournaments() == ("spring-futureeval-2027", "fall-futureeval-2026")


def test_previous_equal_to_current_is_counted_once(monkeypatch, on_fall):
    monkeypatch.setattr(bot_config, "PREVIOUS_SEASONAL_TOURNAMENT", bot_config.FALL_2026_SLUG)
    assert bot_config.seasonal_tournaments() == ("fall-futureeval-2026",)


class _Client:
    def __init__(self):
        self.asked = []

    def get_all_open_questions_from_tournament(self, tid):
        self.asked.append(tid)
        return [f"q-{tid}"]


def test_health_open_questions_cover_both_seasons(monkeypatch, on_spring):
    import forecasting_tools

    client = _Client()
    monkeypatch.setattr(forecasting_tools, "MetaculusClient", lambda: client)
    found = health_check.open_questions("minibench")
    assert found == {"seasonal": ["q-spring-futureeval-2027"], "previous seasonal": ["q-fall-futureeval-2026"],
                     "MiniBench": ["q-minibench"]}


def test_health_open_questions_today_unchanged(monkeypatch, on_fall):
    import forecasting_tools

    monkeypatch.setattr(forecasting_tools, "MetaculusClient", _Client)
    assert list(health_check.open_questions(33132)) == ["seasonal", "MiniBench"]


def test_live_run_queue_marks_both_seasons_seasonal(on_spring):
    import main

    class Q:
        def __init__(self, post):
            self.id_of_post = post
            self.close_time = None

    by_tournament = {"spring-futureeval-2027": [Q(1)], "fall-futureeval-2026": [Q(2)], "minibench": [Q(3)]}
    seasonal = [q for tid in bot_config.seasonal_tournaments() for q in by_tournament.get(tid, [])]
    _, seasonal_by_post = main.run_queue(seasonal, by_tournament["minibench"])
    assert seasonal_by_post == {1: True, 2: True, 3: False}


def test_standings_add_spring_after_the_switch(on_fall, monkeypatch):
    assert health_check.standings_targets(33132) == [("Fall", standings.FALL_PROJECT_ID), ("MiniBench", 33132)]
    monkeypatch.setattr(bot_config, "SEASONAL_TOURNAMENT", "spring-futureeval-2027")
    assert health_check.standings_targets(33132)[1] == ("spring-futureeval-2027", "spring-futureeval-2027")


# ------------------------------------------------------------------- watch


def test_list_finds_only_a_futureeval_spring_2027():
    assert spring_watch.from_list([FALL, CUP]) == []
    found = spring_watch.from_list([FALL, CUP, SPRING])
    assert found == ["tournament list: 'Spring 2027 FutureEval Bot Tournament' (slug spring-futureeval-2027, "
                     "id 33300, starts 2027-01-06T00:00:00Z)"]
    assert spring_watch.from_list({"results": [{"slug": "spring-aib-2027", "name": "x", "id": 1}]})


def test_slugs_404_is_not_found():
    pages = {f"{spring_watch.API}/projects/tournaments/spring-futureeval-2027/": SPRING}
    assert spring_watch.from_slugs(pages.get, ("futureeval-spring-2027",)) == []
    assert spring_watch.from_slugs(pages.get, ("futureeval-spring-2027", "spring-futureeval-2027"))[0].startswith(
        "API by slug: 'Spring 2027")


def test_news_page():
    assert spring_watch.from_news("<h2>Announcing Fall 2026 FutureEval Bot Tournament</h2>") == []
    assert spring_watch.from_news("<h2>Announcing Spring 2027 FutureEval</h2>")


def _wheel(source: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("forecasting_tools/helpers/metaculus_client.py", source)
    return buffer.getvalue()


def _pypi(version: str) -> dict:
    return {"info": {"version": version},
            "releases": {version: [{"filename": f"forecasting_tools-{version}-py3-none-any.whl", "url": "W"}]}}


def test_pypi_reads_only_a_newer_release():
    def never(url):
        raise AssertionError("no download for a release we've seen")

    assert spring_watch.from_pypi(_pypi("0.3.7"), never, "0.3.7") == []
    assert spring_watch.from_pypi(_pypi("0.3.8"), lambda url: _wheel("FE_FALL_2026_ID = 33121\n"), "0.3.7") == []
    found = spring_watch.from_pypi(
        _pypi("0.3.10"), lambda url: _wheel("    FE_SPRING_2027_ID = 33300  # new\n"), "0.3.7")
    assert found == ["forecasting-tools 0.3.10: FE_SPRING_2027_ID = 33300"]


def test_watch_lists_unreadable_sources_and_never_raises():
    def broken(url):
        raise RuntimeError("down")

    result = spring_watch.watch(fetch=broken, text=lambda url: "Spring 2027 FutureEval", file=broken)
    assert result.found == ["FutureEval news page mentions Spring 2027"]
    assert result.unreadable == ["tournament list (RuntimeError)", "API by slug (RuntimeError)", "PyPI (RuntimeError)"]


# -------------------------------------------------------------- health lines


def test_health_not_announced_is_ok(on_fall):
    report = health_check.Report()
    health_check.check_spring(report, look=spring_watch.Watch, notify=lambda *a: pytest.fail("no issue"))
    assert not report.red and not report.warnings
    assert report.ok[0].startswith("Spring 2027 FutureEval: not announced yet")


def test_health_found_warns_and_opens_one_issue(on_fall):
    sent = []
    report = health_check.Report()
    health_check.check_spring(report, look=lambda: spring_watch.Watch(found=["news page"]),
                              notify=lambda title, body: sent.append((title, body)) or True)
    assert not report.red
    assert report.warnings == ["Spring 2027 FutureEval found: news page"]
    assert sent[0][0] == health_check.SPRING_ISSUE_TITLE and "bot-testing-area" in sent[0][1]


def test_health_watch_off_after_the_switch(on_spring):
    report = health_check.Report()
    health_check.check_spring(report, look=lambda: pytest.fail("not looked up"))
    assert report.ok == ["Spring watch off: the seasonal target is spring-futureeval-2027"]


def test_survey_reminder_only_on_6_jan():
    sent = []
    report = health_check.Report()
    health_check.check_survey_reminder("2027-01-05", report, notify=lambda *a: sent.append(a) or True)
    assert not sent and not report.warnings
    health_check.check_survey_reminder("2027-01-06", report, notify=lambda *a: sent.append(a) or True)
    assert sent[0][0] == "Fall post-season survey (2027-01-06)"
    assert report.warnings == ["Tony: fill in the Fall 2026 post-season survey today (required for any prize)"]
    assert not report.red
